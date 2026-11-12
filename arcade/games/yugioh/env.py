"""Yu-Gi-Oh! (EDOPro rules engine) — one duel per episode.

Topology (all real Project Ignis software, nothing re-implemented):
  Multirole (EDOPro duel server, sidecar)  <-- EDOPro protocol -->  WindBot "WindBot-AI" (stock opponent, Rainbow deck)
                                           <-- EDOPro protocol -->  WindBot seat + LlmBridge  <-- JSON/TCP -->  this env  <-- MCP -->  Claude
The bridged seat only knows what the server sends that player (R2). Metrics come
from the engine's own messages (win/turn events + server state), never from the
agent's text (R7). Our seat plays the 40-card Blue-Eyes list; the opponent plays WindBot's Rainbow deck (calibrated).
"""
from __future__ import annotations

import asyncio, json, os, sqlite3, time, urllib.request
from pathlib import Path

from claude_agent_sdk import tool

from arcade.core.env import GameEnv

EPISODE_LIMITS = {"max_continues": 8, "max_turns": 700, "wall_s": 3600}
WINDBOT = Path(os.environ.get("WINDBOT_DIR", "/opt/windbot"))
HOST = os.environ.get("YGO_SERVER_HOST", "multirole")
PORT = int(os.environ.get("YGO_SERVER_PORT", "7911"))
LOBBY = int(os.environ.get("YGO_LOBBY_PORT", "7922"))
VERSION = os.environ.get("YGO_VERSION", "720937")  # client 41.0 / core 11.0, Multirole SERVER_VERSION
DECK = os.environ.get("YGO_DECK", "Blue-Eyes")
OPP_DECK = os.environ.get("YGO_OPP_DECK", "Rainbow")  # chosen by calibration, see analysis/yugioh/rounds.md
TURN_CAP = int(os.environ.get("YGO_TURN_CAP", "30"))  # total turns (both players); see summary.md
DECISION_WAIT_S = 180

SYSTEM = """You are a Yu-Gi-Oh! duelist playing a real duel on the EDOPro rules engine (Master Rule 5, 8000 LP, \
your 40-card Blue-Eyes deck against a scripted AI opponent). The engine asks you for every decision. \
Workflow: call duel_state to see the board and the pending decision, then call choose with the option id(s). \
Each choose returns the next board and decision. Use card_text to read any card's full text — cards often do \
more than their name suggests. Option ids are only valid for the decision they were listed with. \
Play to WIN: deal damage, protect your life points, use your resources. The duel is capped at {cap} total turns; \
at the cap you lose, so close out games. Keep your own commentary very short — spend effort on choices."""


class _Bridge:
    """Line-JSON server the bridged WindBot connects to."""

    def __init__(self):
        self.pending: dict | None = None
        self.events: list[dict] = []
        self.turn_states: list[dict] = []
        self.result: dict | None = None
        self.replay: str | None = None
        self.new_msg = asyncio.Event()
        self.writer: asyncio.StreamWriter | None = None
        self.closed = False

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.writer = writer
        while True:
            line = await reader.readline()
            if not line:
                break
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if m.get("type") == "ask":
                self.pending = m
            else:
                self.events.append(m)
                if m.get("event") == "win":
                    self.result = m
                elif m.get("event") == "turn":
                    self.turn_states.append(m["state"])
                elif m.get("event") == "replay":
                    self.replay = m.get("path")
            self.new_msg.set()
        self.closed = True
        self.new_msg.set()

    async def reply(self, choice):
        self.pending = None
        self.writer.write((json.dumps({"choice": choice}) + "\n").encode())
        await self.writer.drain()


class CardDB:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)

    def text(self, q: str) -> str | None:
        cur = self.db.cursor()
        row = None
        if str(q).isdigit():
            row = cur.execute("select id,name,desc from texts where id=?", (int(q),)).fetchone()
        if not row:
            row = cur.execute("select id,name,desc from texts where lower(name)=lower(?)", (q,)).fetchone()
        if not row:
            row = cur.execute("select id,name,desc from texts where name like ? order by length(name) limit 1", (f"%{q}%",)).fetchone()
        return f"{row[1]} [{row[0]}]\n{row[2]}" if row else None

    def effect_string(self, desc: int) -> str | None:
        code, idx = desc >> 20, desc & 0xFFFFF
        if code <= 0 or idx > 15:
            return None
        row = self.db.execute(f"select name, str{idx + 1} from texts where id=?", (code,)).fetchone()
        if row and row[1]:
            return f"{row[1]}"
        return None


def _card_line(c: dict) -> str:
    if not c:
        return "-"
    if not c.get("code"):
        s = "(face-down card)"
    else:
        s = c["name"]
        if c.get("card_type") == "monster":
            lv = f"L{c['level']}" if "level" in c else (f"R{c['rank']}" if "rank" in c else f"LINK-{c.get('link')}")
            s += f" [{lv} {c.get('attribute', '')} ATK {c.get('atk')}/DEF {c.get('def')} {'/'.join(c.get('subtypes', []))}]"
        elif c.get("card_type"):
            s += f" [{'/'.join(c.get('subtypes', [])) or 'Normal'} {c['card_type']}]"
    if c.get("position"):
        s += f" ({c['position']})"
    if c.get("attacked_this_turn"):
        s += " (already attacked)"
    if c.get("negated"):
        s += " (negated)"
    return s


def render_state(st: dict) -> str:
    me, op = st["me"], st["opponent"]
    who = "YOUR TURN" if st["turn_player"] == "me" else "OPPONENT'S TURN"
    out = [f"TURN {st['turn']} — {who} — phase {st['phase']}"]
    for label, side in (("YOU", me), ("OPPONENT", op)):
        out.append(f"{label}: LP {side['lp']} | hand {side['hand_count']} | deck {side['deck_count']} | extra {side['extra_deck_count']}")
        if side.get("hand") is not None:
            out.append("  Hand: " + ("; ".join(_card_line(c) for c in side["hand"]) or "(empty)"))
        out.append("  Monsters: " + ("; ".join(f"z{c['zone']} {_card_line(c)}" for c in side["monsters"]) or "(none)"))
        out.append("  Spells/Traps: " + ("; ".join(f"z{c['zone']} {_card_line(c)}" for c in side["spells_traps"]) or "(none)"))
        if side["graveyard"]:
            out.append("  Graveyard: " + ", ".join(c["name"] for c in side["graveyard"]))
        if side["banished"]:
            out.append("  Banished: " + ", ".join(c["name"] for c in side["banished"]))
        if side.get("extra_deck"):
            out.append("  Extra Deck: " + ", ".join(c["name"] for c in side["extra_deck"]))
    if st.get("chain"):
        out.append("CHAIN: " + " -> ".join(_card_line(c) for c in st["chain"]))
    return "\n".join(out)


class Env(GameEnv):
    name = "yugioh"
    system_prompt = SYSTEM.format(cap=TURN_CAP)

    async def start(self):
        self.db = CardDB(WINDBOT / "cards.cdb")
        self.bridge = _Bridge()
        self.server = await asyncio.start_server(self.bridge.handle, "127.0.0.1", 0)
        bport = self.server.sockets[0].getsockname()[1]
        self.obs_dir = self.run_dir / ".arcade"
        self.obs_dir.mkdir(exist_ok=True)
        self.logs = self.run_dir / "windbot"
        self.logs.mkdir(exist_ok=True)
        self.room_note = f"arcade-{self.spec.run_id}"[:60]
        pw = os.urandom(4).hex()
        self.m = dict(decisions=0, invalid_choices=0, skipped_normal_summon=0, missed_lethal=0,
                      ended_main_with_options=0, chains_declined=0, chains_taken=0, surrendered_at_cap=False)
        self.decision_log = self.run_dir / "decisions.jsonl"
        self.t_start = time.time()
        # DataContract deserialisation skips C# property initialisers, so EVERY field must be sent.
        create = {"banlistHash": 0, "allowed": 3, "dontCheckDeck": True, "dontShuffleDeck": False,
                  "startingLP": 8000, "startingDrawCount": 5, "drawCountPerTurn": 1, "timeLimitInSeconds": 0,
                  "duelFlags": 190464,  # Master Rule 5
                  "t0Count": 1, "t1Count": 1, "bestOf": 1, "forb": 0, "extraRules": 0, "notes": self.room_note}
        import base64
        cg = base64.b64encode(json.dumps(create).encode()).decode()
        env = {**os.environ, "WINDBOT_BRIDGE": f"127.0.0.1:{bport}", "WINDBOT_REPLAY_DIR": str(self.run_dir / "replay"),
               "WINDBOT_REPLAY_NAME": self.spec.run_id}
        self.me_proc = await asyncio.create_subprocess_exec(
            "dotnet", str(WINDBOT / "WindBot.dll"), "Name=Claude", f"Deck={DECK}", f"Host={HOST}", f"Port={PORT}",
            f"Version={VERSION}", f"HostInfo={pw}", f"CreateGame={cg}", "Chat=false",
            cwd=str(WINDBOT), env=env, stdout=open(self.logs / "me.log", "wb"), stderr=asyncio.subprocess.STDOUT)
        rid = await self._find_room()
        oenv = {k: v for k, v in os.environ.items() if not k.startswith("WINDBOT_")}
        self.opp_proc = await asyncio.create_subprocess_exec(
            "dotnet", str(WINDBOT / "WindBot.dll"), "Name=WindBot-AI", f"Deck={OPP_DECK}", f"Host={HOST}", f"Port={PORT}",
            f"Version={VERSION}", f"HostInfo={pw}", f"RoomId={rid}", "Chat=false",
            cwd=str(WINDBOT), env=oenv, stdout=open(self.logs / "opp.log", "wb"), stderr=asyncio.subprocess.STDOUT)
        await self._wait_decision(120)

    async def _find_room(self) -> int:
        url = f"http://{HOST}:{LOBBY}/"
        for _ in range(60):
            try:
                rooms = json.loads(await asyncio.to_thread(lambda: urllib.request.urlopen(url, timeout=5).read()))["rooms"]
                for r in rooms:
                    if r.get("roomnotes") == self.room_note:
                        return r["roomid"]
            except Exception:
                pass
            await asyncio.sleep(1)
        raise RuntimeError("room never appeared in the Multirole lobby")

    async def _wait_decision(self, timeout: float) -> None:
        end = time.time() + timeout
        while self.bridge.pending is None and self.bridge.result is None and not self.bridge.closed:
            self.bridge.new_msg.clear()
            left = end - time.time()
            if left <= 0:
                return
            try:
                await asyncio.wait_for(self.bridge.new_msg.wait(), timeout=left)
            except asyncio.TimeoutError:
                return
        # A win event may be followed by the replay a moment later.
        if self.bridge.result is not None and self.bridge.replay is None:
            try:
                await asyncio.wait_for(self._until(lambda: self.bridge.replay or self.bridge.closed), 15)
            except asyncio.TimeoutError:
                pass

    async def _until(self, pred):
        while not pred():
            self.bridge.new_msg.clear()
            await self.bridge.new_msg.wait()

    async def close(self):
        for p in (getattr(self, "me_proc", None), getattr(self, "opp_proc", None)):
            if p and p.returncode is None:
                try:
                    p.kill()
                except ProcessLookupError:
                    pass
        if getattr(self, "server", None):
            self.server.close()
        self.final_state = (self.bridge.result or {}).get("state") if hasattr(self, "bridge") else None

    # ---------------------------------------------------------------- view

    def _describe_option(self, kind: str, o: dict) -> str:
        a = o.get("action")
        s = f"  {o['id']}: {a}"
        if o.get("card"):
            s += f" — {_card_line(o['card'])}"
            if o["card"].get("location") not in (None, "MonsterZone", "SpellZone"):
                s += f" (in {o['card']['location']})"
        if o.get("position"):
            s += f" — {o['position']}"
        if o.get("desc") is not None and a in ("activate", "option"):
            eff = self.db.effect_string(int(o["desc"]))
            if eff:
                s += f' — effect: "{eff}"'
        if o.get("can_direct_attack"):
            s += " (can attack directly)"
        return s

    def view(self) -> str:
        b = self.bridge
        if b.result is not None or (b.pending is None and b.closed):
            return "DUEL OVER. " + self._result_line()
        p = b.pending
        if p is None:
            return "Waiting for the opponent… call duel_state again."
        req, kind = p["req"], p["kind"]
        lines = [render_state(p["state"]), "", f"DECISION ({kind})"]
        if kind in ("select_card", "tribute"):
            lines.append(f"Select between {req['min']} and {req['max']} card(s) — purpose: {req['hint']}"
                         + (" (you may choose none to cancel)" if req.get("cancelable") else ""))
        elif kind == "effect_yn":
            eff = self.db.effect_string(int(req.get("desc", 0)))
            lines.append(f"Activate the effect of {_card_line(req.get('card'))}?" + (f' Effect: "{eff}"' if eff else ""))
        elif kind == "yes_no":
            eff = self.db.effect_string(int(req.get("desc", 0)))
            lines.append("Yes/no question" + (f': "{eff}"' if eff else f" (system prompt #{req.get('desc')})"))
        elif kind == "chain":
            lines.append("You may activate a card/effect in response (chain)" + (" — FORCED" if req.get("forced") else ""))
        elif kind == "position":
            lines.append(f"Choose the battle position for {req.get('card_name')}")
        else:
            lines.append("Choose exactly one option id")
        lines += [self._describe_option(kind, o) for o in req["options"]]
        return "\n".join(lines)

    def _result_line(self) -> str:
        r = self.bridge.result
        if r is None:
            return "The duel ended without a result (connection closed)."
        st = r["state"]
        return f"Result: {r['result'].upper()}. Final LP — you {st['me']['lp']}, opponent {st['opponent']['lp']}. Turns: {st['turn']}."

    def _write_obs(self, text: str) -> None:
        """What the agent just saw — the only game info policies may read (R2)."""
        rec = {"t": time.time(), "pending": self.bridge.pending, "text": text,
               "duel_over": self.bridge.result is not None}
        tmp = self.obs_dir / "last_obs.json.tmp"
        tmp.write_text(json.dumps(rec))
        tmp.replace(self.obs_dir / "last_obs.json")

    # ------------------------------------------------------------- metrics hooks

    def _score_decision(self, p: dict, picks: list[int]) -> None:
        kind, req, st = p["kind"], p["req"], p["state"]
        opts = {o["id"]: o for o in req["options"]}
        chosen = [opts[i]["action"] for i in picks if i in opts]
        opp = st["opponent"]
        if kind == "idle" and st["phase"] in ("Main1", "Main2"):
            acts = {o["action"] for o in req["options"]}
            if "end_turn" in chosen and "normal_summon" in acts and st["phase"] == "Main1":
                self.m["skipped_normal_summon"] += 1
            if "end_turn" in chosen and len(acts - {"end_turn", "go_to_battle_phase", "change_position"}) > 0:
                self.m["ended_main_with_options"] += 1
        if kind in ("idle", "battle"):
            # Missed lethal from PUBLIC info: opponent has no monsters, my attackers' total ATK >= their LP.
            attackers = [o["card"] for o in req["options"] if o["action"] == "attack"]
            if kind == "idle" and "go_to_battle_phase" in {o["action"] for o in req["options"]}:
                attackers = [c for c in st["me"]["monsters"] if c.get("position") == "face-up attack" and not c.get("attacked_this_turn")]
            dmg = sum(c.get("atk") or 0 for c in attackers)
            if not opp["monsters"] and attackers and dmg >= opp["lp"] and any(a in ("end_turn", "go_to_main_phase_2") for a in chosen):
                self.m["missed_lethal"] += 1
        if kind == "chain":
            if "do_not_chain" in chosen:
                self.m["chains_declined"] += 1
            else:
                self.m["chains_taken"] += 1

    # ------------------------------------------------------------------ tools

    def tools(self):
        @tool("duel_state", "Show the current board (both sides, public info only) and the decision you must make now.", {})
        async def duel_state(args):
            await self._wait_decision(DECISION_WAIT_S)
            v = self.view()
            self._write_obs(v)
            self.log_action("duel_state", args, v)
            return self.text(v)

        @tool("choose", "Answer the pending decision with option id(s). For single-choice decisions pass one id, "
                        "for card selections pass between min and max ids (empty list cancels when allowed).",
              {"type": "object", "properties": {"option_ids": {"type": "array", "items": {"type": "integer"}}},
               "required": ["option_ids"]})
        async def choose(args):
            b = self.bridge
            ids = args.get("option_ids")
            if isinstance(ids, int):
                ids = [ids]
            ids = [int(i) for i in (ids or [])]
            if b.result is not None:
                return self.text("DUEL OVER. " + self._result_line())
            p = b.pending
            if p is None:
                await self._wait_decision(DECISION_WAIT_S)
                return self.text("No decision was pending; here is the current one:\n" + self.view())
            req, kind = p["req"], p["kind"]
            valid = {o["id"] for o in req["options"]}
            err = None
            if any(i not in valid for i in ids):
                err = f"invalid option id(s) {ids}; valid ids are {sorted(valid)}"
            elif kind in ("select_card", "tribute"):
                n = len(set(ids))
                if not (req["min"] <= n <= req["max"]) and not (n == 0 and req.get("cancelable")):
                    err = f"pick between {req['min']} and {req['max']} distinct ids"
            elif len(ids) != 1:
                err = "this decision takes exactly one option id"
            if err:
                self.m["invalid_choices"] += 1
                msg = f"ERROR: {err}. The decision is still pending:\n" + self.view()
                self._write_obs(msg)
                self.log_action("choose", args, msg, error=True)
                return self.text(msg)
            self.m["decisions"] += 1
            self._score_decision(p, ids)
            with self.decision_log.open("a") as f:
                f.write(json.dumps({"kind": kind, "turn": p["state"]["turn"], "phase": p["state"]["phase"],
                                    "options": req["options"], "picked": ids,
                                    "lp": [p["state"]["me"]["lp"], p["state"]["opponent"]["lp"]],
                                    "state": p["state"], "req": {k: v for k, v in req.items() if k != "options"}}) + "\n")
            choice = ids if kind in ("select_card", "tribute") else ids[0]
            # Turn cap: at the next idle decision past the cap the seat concedes (counts as a loss).
            if kind == "idle" and p["state"]["turn"] > TURN_CAP:
                choice = -99
                self.m["surrendered_at_cap"] = True
            await b.reply(choice)
            await self._wait_decision(DECISION_WAIT_S)
            v = self.view()
            self._write_obs(v)
            self.log_action("choose", args, v)
            return self.text(v)

        @tool("card_text", "Read a card's full name and rules text (by name or passcode).",
              {"type": "object", "properties": {"card": {"type": "string"}}, "required": ["card"]})
        async def card_text(args):
            t = self.db.text(str(args.get("card", ""))) or "No such card."
            self.log_action("card_text", args, t)
            return self.text(t)

        return [duel_state, choose, card_text]

    def task_prompt(self) -> str:
        return ("A duel is starting. Call duel_state, then keep answering every decision with choose until the duel "
                "is over (the tool result will say DUEL OVER).")

    def is_done(self) -> bool:
        b = self.bridge
        return b.result is not None or (b.closed and b.pending is None)

    def metrics(self) -> dict:
        b = self.bridge
        r = b.result
        st = (r or {}).get("state") or (b.turn_states[-1] if b.turn_states else None)
        out = dict(self.m)
        out["outcome"] = (r["result"].lower() if r else "no_result")
        if out["surrendered_at_cap"]:
            out["outcome"] = "turn_cap"
        out["win"] = out["outcome"] == "win"
        if st:
            out.update(turns=st["turn"], my_lp=st["me"]["lp"], opp_lp=st["opponent"]["lp"],
                       lp_dealt=8000 - st["opponent"]["lp"] if st["opponent"]["lp"] <= 8000 else 0,
                       lp_taken=8000 - st["me"]["lp"] if st["me"]["lp"] <= 8000 else 0,
                       my_gy_monsters=sum(1 for c in st["me"]["graveyard"] if c.get("card_type") == "monster"),
                       cards_left_in_hand=st["me"]["hand_count"])
        went_first = None
        if b.turn_states:
            went_first = b.turn_states[0]["turn_player"] == "me"
        out["went_first"] = went_first
        out["duel_wall_s"] = round(time.time() - self.t_start, 1)
        return out

    def artifacts(self) -> dict:
        a = {"decisions": str(self.decision_log)}
        if self.bridge.replay:
            a["replay"] = str(self.run_dir / "replay" / Path(self.bridge.replay).name)
        return a
