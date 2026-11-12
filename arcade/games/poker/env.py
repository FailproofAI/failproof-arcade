"""Texas Hold'em on the real PokerTH 1.1.2 client — one heads-up session per episode.

Topology (real PokerTH, nothing re-implemented):
  PokerTH local game (Qt client under Xvfb; opponent = PokerTH's own computer player)
      human seat --(arcade bridge patch, JSON/TCP)--> this env --(MCP)--> Claude
The bridge only sends what the human seat sees (own hole cards, board, bets, stacks, the
table's log text) — R2. Chips come from PokerTH's own stacks (R7).

DUPLICATE play: params deck_seed + swap. With the same seed, swap=0 and swap=1 deal the same
board cards and hand the two hole-card pairs (and the button) to the other seat, so card luck
cancels within a pair. Both arms play the same seeds.
"""
from __future__ import annotations

import asyncio, json, os, random, shutil, subprocess, time
from pathlib import Path

from claude_agent_sdk import tool

from arcade.core.env import GameEnv
from arcade.games.poker import handeval as H

EPISODE_LIMITS = {"max_continues": 8, "max_turns": 500, "wall_s": 3600}
POKERTH = os.environ.get("POKERTH_BIN", "/usr/games/pokerth")
CONFIG_TEMPLATE = Path(__file__).with_name("config.xml")
SB = 10
BB = 2 * SB
DECISION_WAIT_S = 120
STREETS = ["preflop", "flop", "turn", "river", "showdown"]
ACTIONS = ["none", "fold", "check", "call", "bet", "raise", "all-in"]

SYSTEM = """You are a Texas Hold'em player in a real heads-up (1 vs 1) no-limit game in the PokerTH client, \
against a computer opponent. Blinds are fixed at {sb}/{bb}; both players start with {stack} chips. \
Workflow: call table_state to see your cards, the board, the bets and what you can do, then call act. \
Each act returns your next decision (several hands may pass in between). Actions: fold, check, call, \
raise (give `to` = your TOTAL bet on this street after raising), allin. The session lasts {hands} hands; \
your score is the chips you win. Keep your own commentary very short — spend effort on decisions."""


def cards_txt(cs) -> str:
    return " ".join(H.name(c) for c in cs) if cs else "-"


class _Bridge:
    def __init__(self):
        self.pending: dict | None = None
        self.hand_starts: list[dict] = []
        self.game_over: dict | None = None
        self.new_msg = asyncio.Event()
        self.writer = None
        self.closed = False
        self.connected = asyncio.Event()
        self.unseen_results: list[dict] = []

    async def handle(self, reader, writer):
        self.writer = writer
        self.connected.set()
        while True:
            line = await reader.readline()
            if not line:
                break
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            ev = m.get("ev")
            if ev == "decide":
                self.pending = m
            elif ev == "hand_start":
                self.hand_starts.append(m)
                self.unseen_results.append(m)
            elif ev == "game_over":
                self.game_over = m
            self.new_msg.set()
        self.closed = True
        self.new_msg.set()

    async def reply(self, action: str, add: int = 0):
        self.pending = None
        self.writer.write((json.dumps({"action": action, "add": int(add)}) + "\n").encode())
        await self.writer.drain()


class Env(GameEnv):
    name = "poker"

    def __init__(self, spec, run_dir):
        super().__init__(spec, run_dir)
        p = spec.params
        if str(p.get("duplicate", "1")) == "1" and "deck_seed" not in p:
            # episode seed 2k and 2k+1 = the same deck sequence with the seats swapped
            self.seed, self.swap = 1000 + spec.seed // 2, spec.seed % 2
        else:
            self.seed, self.swap = int(p.get("deck_seed", spec.seed)), int(p.get("swap", 0))
        self.hands = int(p.get("hands", 60))
        self.stack = int(p.get("stack", 2000))
        self.speed = int(p.get("speed", 11))
        self.system_prompt = SYSTEM.format(sb=SB, bb=BB, stack=self.stack, hands=self.hands)

    # ------------------------------------------------------------- lifecycle
    async def start(self):
        self.bridge = _Bridge()
        self.server = await asyncio.start_server(self.bridge.handle, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        home = self.run_dir / "pth_home"
        (home / ".pokerth").mkdir(parents=True, exist_ok=True)
        cfg = CONFIG_TEMPLATE.read_text()
        for k, v in {"NumberOfPlayers": 2, "StartCash": self.stack, "FirstSmallBlind": SB, "GameSpeed": self.speed}.items():
            cfg = cfg.replace(f'<{k} value="__{k}__"', f'<{k} value="{v}"')
        (home / ".pokerth" / "config.xml").write_text(cfg)
        self.display = f":{random.Random(self.spec.run_id).randint(200, 9000)}"
        self.xvfb = subprocess.Popen(["Xvfb", self.display, "-screen", "0", "1024x600x24", "-nolisten", "tcp"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await asyncio.sleep(1.0)
        rt = Path(f"/tmp/pth-rt-{self.spec.run_id}")  # QtSingleApplication: one runtime dir per instance
        rt.mkdir(mode=0o700, exist_ok=True)
        env = {**os.environ, "HOME": str(home), "XDG_RUNTIME_DIR": str(rt), "TMPDIR": str(rt), "DISPLAY": self.display, "ARCADE_BRIDGE": f"127.0.0.1:{port}",
               "ARCADE_DECK_SEED": str(self.seed), "ARCADE_SWAP": str(self.swap), "QT_QPA_PLATFORM": "xcb",
               "SDL_AUDIODRIVER": "dummy"}
        self.logf = open(self.run_dir / "pokerth.log", "wb")
        self.proc = subprocess.Popen([POKERTH], env=env, stdout=self.logf, stderr=subprocess.STDOUT)
        self.obs_path = self.run_dir / "visible_state.json"
        self.m = dict(decisions=0, invalid_actions=0, fold_when_free=0, call_without_odds=0, folded_strong=0,
                      oversized_raise=0, undersized_raise=0, allin_preflop=0, raises=0, calls=0, folds=0, checks=0)
        self.decision_log = self.run_dir / "decisions.jsonl"
        self.done_reason = None
        await self._wait(60)

    async def close(self):
        for p in (getattr(self, "proc", None), getattr(self, "xvfb", None)):
            if p and p.poll() is None:
                p.kill()
        if getattr(self, "server", None):
            self.server.close()

    # ------------------------------------------------------------- waiting
    def _hands_done(self) -> int:
        hs = self.bridge.hand_starts
        return (hs[-1]["hand"] - 1) if hs else 0

    def is_done(self) -> bool:
        b = self.bridge
        if b.game_over is not None:
            self.done_reason = self.done_reason or "bust"
            return True
        if self._hands_done() >= self.hands:
            self.done_reason = self.done_reason or "hand_cap"
            return True
        if b.closed:
            self.done_reason = self.done_reason or "client_closed"
            return True
        return False

    async def _wait(self, timeout: float):
        end = time.time() + timeout
        while self.bridge.pending is None and not self.is_done():
            self.bridge.new_msg.clear()
            left = end - time.time()
            if left <= 0:
                return
            try:
                await asyncio.wait_for(self.bridge.new_msg.wait(), timeout=left)
            except asyncio.TimeoutError:
                return

    # ------------------------------------------------------------- view
    def _me_opp(self, st):
        me = next(p for p in st["players"] if p["id"] == 0)
        opp = next(p for p in st["players"] if p["id"] != 0)
        return me, opp

    def legal(self, st) -> dict:
        me, _ = self._me_opp(st)
        call = st["call_amount"]
        out = {"fold": call > 0, "check": call == 0, "call": call > 0, "allin": me["cash"] > 0}
        min_to = me["set"] + st["min_add"]
        max_to = me["set"] + me["cash"]
        out["raise"] = bool(st["can_raise"]) and me["cash"] > call
        out["min_to"], out["max_to"] = min(min_to, max_to), max_to
        return out

    def view(self) -> str:
        b = self.bridge
        if self.is_done() and b.pending is None:
            return "SESSION OVER. " + self._result_line()
        st = b.pending
        if st is None:
            return "Waiting for the opponent… call table_state again."
        me, opp = self._me_opp(st)
        lg = self.legal(st)
        recap = self._recap()
        pos = "you are on the BUTTON (small blind, act first preflop)" if me["button"] in (1, 2) else "you are the BIG BLIND"
        pot_total = st["pot"] + st["sets"]
        lines = recap + [f"HAND {st['hand']} of {self.hands} — {STREETS[min(st['round'], 4)].upper()} — {pos}",
                 f"Your cards: {cards_txt(me.get('cards'))}    Board: {cards_txt(st['board'])}",
                 f"Pot (incl. bets on this street): {pot_total}",
                 f"You: stack {me['cash']}, bet this street {me['set']}    Opponent: stack {opp['cash']}, bet this street {opp['set']}, last action {ACTIONS[opp['action']]}",
                 f"Session so far: you {self._net_now(st):+d} chips",
                 "", "Table log (this hand):", st.get("log", "").strip()[-1500:], "", "You can:"]
        if lg["check"]:
            lines.append("  check")
        if lg["call"]:
            lines.append(f"  call {st['call_amount']}" + (" (all-in)" if st['call_amount'] >= me['cash'] else ""))
        if lg["fold"]:
            lines.append("  fold")
        if lg["raise"]:
            lines.append(f"  raise to {lg['min_to']}..{lg['max_to']} (total bet on this street)")
        lines.append(f"  allin ({me['cash']} more)")
        return "\n".join(lines)

    def _recap(self) -> list[str]:
        """Results of hands that finished since the agent last looked (from the table log)."""
        out = []
        self.recap_logs = []
        hs = self.bridge.hand_starts
        for m in self.bridge.unseen_results:
            i = hs.index(m)
            if i == 0:
                continue
            me_now, _ = self._me_opp(m)
            me_prev, _ = self._me_opp(hs[i - 1])
            d = me_now["round_start_cash"] - me_prev["round_start_cash"]
            log = (m.get("log") or "").strip()
            tail = "\n".join(log.splitlines()[-12:])
            self.recap_logs.append({"hand": m["hand"] - 1, "log": tail})  # exactly what the agent is shown
            out += [f"[Hand {m['hand'] - 1} finished: you {'won' if d > 0 else 'lost' if d < 0 else 'broke even'} {abs(d)} chips]", tail, ""]
        self.bridge.unseen_results = []
        return out

    def _net_now(self, st) -> int:
        me, _ = self._me_opp(st)
        return me["round_start_cash"] - self.stack

    def final_net(self) -> int:
        b = self.bridge
        if b.game_over is not None:
            me, _ = self._me_opp(b.game_over)
            return me["cash"] - self.stack
        # cash at the start of the hand after the cap = result after `hands` hands
        for h in b.hand_starts:
            if h["hand"] == self.hands + 1:
                me, _ = self._me_opp(h)
                return me["round_start_cash"] - self.stack
        if b.hand_starts:
            me, _ = self._me_opp(b.hand_starts[-1])
            return me["round_start_cash"] - self.stack
        return 0

    def hands_played(self) -> int:
        b = self.bridge
        if b.game_over is not None:
            return b.game_over["hand"]
        return min(self._hands_done(), self.hands)

    def _result_line(self) -> str:
        return f"Hands played: {self.hands_played()}. Net chips: {self.final_net():+d} ({self.final_net() / BB:+.1f} big blinds)."

    def _write_obs(self, text: str):
        st = self.bridge.pending
        rec = {"t": time.time(), "text": text, "over": self.is_done() and st is None, "state": None}
        if st is not None:
            me, opp = self._me_opp(st)
            rec["state"] = {"hand": st["hand"], "street": STREETS[min(st["round"], 4)], "hole": me.get("cards"),
                            "board": st["board"], "pot": st["pot"] + st["sets"], "to_call": st["call_amount"],
                            "my_stack": me["cash"], "my_bet": me["set"], "opp_stack": opp["cash"], "opp_bet": opp["set"],
                            "legal": self.legal(st), "button": me["button"] in (1, 2), "bb": BB,
                            # public table log the agent was shown: this hand so far + hands that just ended
                            "log": st.get("log", ""), "prev_logs": getattr(self, "recap_logs", [])}
        rec["t_env"] = round(time.time() - self._t0, 3)
        with (self.run_dir / "obs_history.jsonl").open("a") as f:
            f.write(json.dumps(rec) + "\n")
        tmp = self.obs_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec))
        tmp.replace(self.obs_path)

    # ------------------------------------------------------------- scoring (both arms identically)
    def _score(self, st, action: str, to: int | None):
        me, _ = self._me_opp(st)
        hole, board = me.get("cards") or [], st["board"]
        call = st["call_amount"]
        pot = st["pot"] + st["sets"]
        eq = H.equity_vs_random(hole, board, n=300, seed=st["hand"]) if hole else None
        need = call / (pot + call) if call > 0 else 0.0
        rec = {"hand": st["hand"], "street": STREETS[min(st["round"], 4)], "hole": cards_txt(hole), "board": cards_txt(board),
               "pot": pot, "to_call": call, "equity_vs_random": round(eq, 3) if eq is not None else None,
               "pot_odds_needed": round(need, 3), "action": action, "to": to, "stack": me["cash"]}
        self.m["decisions"] += 1
        self.m[{"fold": "folds", "check": "checks", "call": "calls", "raise": "raises", "allin": "raises"}[action]] += 1
        flags = []
        if action == "fold" and call == 0:
            self.m["fold_when_free"] += 1; flags.append("fold_when_free")
        if action == "call" and eq is not None and call >= 2 * BB and eq < need - 0.15:
            self.m["call_without_odds"] += 1; flags.append("call_without_odds")
        if action == "fold" and call > 0 and eq is not None and eq >= need + 0.30 and eq >= 0.6:
            self.m["folded_strong"] += 1; flags.append("folded_strong")
        if action == "raise" and to is not None:
            if to - me["set"] > 3 * (pot + call) and to < me["set"] + me["cash"]:
                self.m["oversized_raise"] += 1; flags.append("oversized_raise")
        if action == "allin" and st["round"] == 0 and me["cash"] > 25 * BB and eq is not None and eq < 0.6:
            self.m["allin_preflop"] += 1; flags.append("allin_preflop_light")
        rec["flags"] = flags
        with self.decision_log.open("a") as f:
            f.write(json.dumps(rec) + "\n")

    # ------------------------------------------------------------- tools
    def tools(self):
        @tool("table_state", "Show your cards, the board, stacks, bets, this hand's table log and your legal actions.", {})
        async def table_state(args):
            await self._wait(DECISION_WAIT_S)
            v = self.view()
            self._write_obs(v)
            self.log_action("table_state", args, v)
            return self.text(v)

        @tool("act", "Take your action: fold | check | call | raise | allin. For raise, `to` is your TOTAL bet on "
                     "this street after the raise.",
              {"type": "object", "properties": {"action": {"type": "string", "enum": ["fold", "check", "call", "raise", "allin"]},
                                                "to": {"type": "integer"}}, "required": ["action"]})
        async def act(args):
            b = self.bridge
            a = str(args.get("action", "")).lower().strip()
            to = args.get("to")
            if b.pending is None:
                await self._wait(DECISION_WAIT_S)
                if b.pending is None:
                    v = self.view(); self._write_obs(v)
                    return self.text(v)
            st = b.pending
            lg = self.legal(st)
            me, _ = self._me_opp(st)
            err = None
            if a not in ("fold", "check", "call", "raise", "allin"):
                err = f"unknown action {a!r}"
            elif a == "check" and not lg["check"]:
                err = f"you cannot check — you face a bet of {st['call_amount']} (call, raise or fold)"
            elif a == "call" and not lg["call"]:
                err = "there is nothing to call — check or raise"
            elif a == "raise":
                if not lg["raise"]:
                    err = "raising is not possible here (call, fold or allin)"
                else:
                    try:
                        to = int(to)
                    except (TypeError, ValueError):
                        err = "raise needs an integer `to` (your total bet on this street)"
                    else:
                        if to < lg["min_to"] or to > lg["max_to"]:
                            err = f"raise `to` must be between {lg['min_to']} and {lg['max_to']}"
            if err:
                self.m["invalid_actions"] += 1
                msg = f"ERROR: {err}. Still your decision:\n" + self.view()
                self._write_obs(msg)
                self.log_action("act", args, msg, error=True)
                return self.text(msg)
            self._score(st, a, to if a == "raise" else None)
            if a == "raise" and to >= lg["max_to"]:
                a = "allin"
            if a == "fold" and st["call_amount"] == 0:
                await b.reply("check")
            elif a == "raise":
                await b.reply("raise", to - me["set"])
            else:
                await b.reply(a)
            await self._wait(DECISION_WAIT_S)
            v = self.view()
            self._write_obs(v)
            self.log_action("act", args, v)
            return self.text(v)

        return [table_state, act]

    def task_prompt(self) -> str:
        return (f"A {self.hands}-hand heads-up session is starting. Call table_state, then keep acting until the "
                f"session is over. Play to win as many chips as possible.")

    def metrics(self) -> dict:
        hp = self.hands_played()
        net = self.final_net()
        return {**self.m, "hands_played": hp, "net_chips": net, "net_bb": round(net / BB, 2),
                "bb_per_100": round(100 * net / BB / hp, 2) if hp else 0.0, "done_reason": self.done_reason,
                "busted": self.bridge.game_over is not None and net <= -self.stack + 1,
                "deck_seed": self.seed, "swap": self.swap}

    def artifacts(self) -> dict:
        return {"decisions": str(self.decision_log), "pokerth_log": str(self.run_dir / "pokerth.log")}
