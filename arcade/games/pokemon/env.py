"""Pokémon Showdown gen9randombattle vs poke-env's SimpleHeuristicsPlayer.

The agent is a poke-env Player whose choose_move() parks on a future that the
MCP tools resolve. Every observation the agent gets is ALSO written verbatim to
<run_dir>/visible_state.json — that file is the only game state policies may read
(R2: policies see exactly what the agent saw, nothing more).

Deliberately NOT shown to the agent (both arms): type-effectiveness numbers. The
protocol gives types; knowing the chart is the player's job — and the policy arm's
edge, if any, comes from the coach knowing it.
"""
from __future__ import annotations
import asyncio, json, os, re, sys, threading, time, uuid
from pathlib import Path

# poke-env imports orjson only for loads() and JSONDecodeError, which json also has.
# orjson itself is not installed (see [tool.uv] in pyproject.toml).
sys.modules.setdefault("orjson", json)

from claude_agent_sdk import tool
from poke_env import AccountConfiguration
from poke_env.player import Player, SimpleHeuristicsPlayer
from poke_env.concurrency import POKE_LOOP

from arcade.core.env import GameEnv

EPISODE_LIMITS = {"max_continues": 8, "max_turns": 600, "wall_s": 1800}
FORMAT = "gen9randombattle"
_server_lock = asyncio.Lock()


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


async def _ensure_server():
    async with _server_lock:
        # No pipes: the server is a detached grandchild and must not hold our stdout open.
        p = await asyncio.create_subprocess_exec("pokemon-server", stdout=asyncio.subprocess.DEVNULL,
                                                 stderr=asyncio.subprocess.DEVNULL)
        if await asyncio.wait_for(p.wait(), 120):
            raise RuntimeError("showdown server failed to start (see /tmp/showdown.log)")


class AgentPlayer(Player):
    """choose_move runs on poke-env's own loop (POKE_LOOP, another thread). The
    harness loop talks to it only through thread-safe primitives."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.pending: asyncio.Future | None = None   # lives on POKE_LOOP
        self.battle = None
        self.waiting = threading.Event()             # a decision is pending

    async def choose_move(self, battle):
        self.battle = battle
        self.pending = asyncio.get_running_loop().create_future()
        self.waiting.set()
        try:
            return await self.pending
        finally:
            self.waiting.clear()
            self.pending = None

    def decide(self, order) -> bool:
        fut = self.pending
        if fut is None or fut.done() or not self.waiting.is_set():
            return False
        self.waiting.clear()
        POKE_LOOP.call_soon_threadsafe(lambda: fut.done() or fut.set_result(order))
        return True


class Env(GameEnv):
    name = "pokemon"
    system_prompt = (
        "You are playing a Pokémon Showdown random battle (Generation 9, singles) against a bot. "
        "Your goal is to WIN. Each tool call returns the current battle state. On your turn, call "
        "use_move (optionally terastallizing) or switch. Opponent information shows only what has "
        "been revealed so far. Keep playing until the battle is over.")

    def __init__(self, spec, run_dir):
        super().__init__(spec, run_dir)
        self.replays = run_dir / "replays"
        self.replays.mkdir(exist_ok=True)
        self.visible = run_dir / "visible_state.json"
        self.task = None
        self.log_seen = 0
        self.actions = 0
        self.invalid = 0
        self.forfeited = False

    async def start(self):
        await _ensure_server()
        tag = uuid.uuid4().hex[:8]
        self.me = AgentPlayer(AccountConfiguration(f"arcAgent{tag}", None), battle_format=FORMAT,
                              save_replays=str(self.replays), max_concurrent_battles=1)
        self.opponent = self.spec.params.get("opponent", "heuristic")
        self.fp_proc = None
        if self.opponent == "foulplay":
            # Foul Play (pmariglia/foul-play @ pinned commit, see docker/pokemon-fp.Dockerfile):
            # an MCTS bot on poke-engine. One process per battle, accepts our challenge.
            fp_user = f"arcFP{tag}"
            self.opp = None
            self.fp_log = (self.run_dir / "foulplay.log").open("w")
            env = {**os.environ, "PYTHONPATH": os.environ.get("FP_PYTHONPATH", "/opt/fp-packages"), "FP_LOCAL_LOGIN": "1"}
            self.fp_proc = await asyncio.create_subprocess_exec(
                "python3", "run.py", "--websocket-uri", "ws://127.0.0.1:8000/showdown/websocket",
                "--ps-username", fp_user, "--bot-mode", "accept_challenge", "--pokemon-format", FORMAT,
                "--run-count", "1", "--search-time-ms", str(self.spec.params.get("fp_ms", 1000)),
                "--search-parallelism", str(self.spec.params.get("fp_par", 1)), "--log-level", "INFO",
                cwd="/opt/foul-play", env=env, stdout=self.fp_log, stderr=asyncio.subprocess.STDOUT)
            t0 = time.time()
            while "Waiting for a" not in (self.run_dir / "foulplay.log").read_text(errors="replace"):
                if self.fp_proc.returncode is not None or time.time() - t0 > 180:
                    raise RuntimeError("foul play did not come up: " + (self.run_dir / "foulplay.log").read_text()[-800:])
                await asyncio.sleep(0.5)
            self.task = asyncio.create_task(self.me.send_challenges(fp_user, 1))
        else:
            self.opp = SimpleHeuristicsPlayer(AccountConfiguration(f"arcBot{tag}", None), battle_format=FORMAT,
                                              max_concurrent_battles=1)
            self.task = asyncio.create_task(self.me.battle_against(self.opp, n_battles=1))
        await self._wait_decision(timeout=300)

    async def close(self):
        b = self.me.battle if hasattr(self, "me") else None
        if b is not None and not b.finished:
            # Unfinished at the cap: forfeit so the server closes the room; scored as a loss.
            try:
                asyncio.run_coroutine_threadsafe(
                    self.me.ps_client.send_message("/forfeit", b.battle_tag), POKE_LOOP).result(10)
                self.forfeited = True
            except Exception:
                pass
        if self.task:
            try:
                await asyncio.wait_for(self.task, 30)
            except Exception:
                self.task.cancel()
        for p in (getattr(self, "me", None), getattr(self, "opp", None)):
            try:
                await p.ps_client.stop_listening()
            except Exception:
                pass
        fp = getattr(self, "fp_proc", None)
        if fp is not None and fp.returncode is None:
            try:
                await asyncio.wait_for(fp.wait(), 20)   # it exits by itself after its 1 battle
            except Exception:
                fp.kill()

    def task_prompt(self) -> str:
        return ("A new random battle has started. Here is the current state:\n" + self.state() +
                "\n\nPlay the battle to the end and try to win. Make one decision per turn with use_move or switch.")

    # ----- observation -------------------------------------------------------
    async def _wait_decision(self, timeout=120):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.task and self.task.done():
                return
            b = self.me.battle
            if b is not None and b.finished:
                return
            if self.me.waiting.is_set():
                return
            await asyncio.sleep(0.1)

    def _battle(self):
        b = self.me.battle
        if b is None and self.me.battles:
            b = next(iter(self.me.battles.values()))
        return b

    @staticmethod
    def _tera_map(b) -> dict:
        """Own tera types come from the server request (the player's own team sheet)."""
        out = {}
        for q in ((b.last_request or {}).get("side") or {}).get("pokemon", []):
            sp = _norm(q.get("details", "").split(",")[0])
            if q.get("teraType"):
                out[sp] = q["teraType"].lower()
        return out

    @staticmethod
    def _mon(p, mine: bool, tera: dict | None = None) -> dict:
        d = {"species": p.species, "types": [t.name.lower() for t in p.types if t],
             "hp": f"{round(p.current_hp_fraction * 100)}%", "status": p.status.name if p.status else None,
             "fainted": p.fainted}
        if p.is_terastallized:
            d["terastallized"] = p.tera_type.name.lower() if p.tera_type else True
        if p.boosts:
            bo = {k: v for k, v in p.boosts.items() if v}
            if bo:
                d["boosts"] = bo
        if mine:
            d["hp"] = f"{p.current_hp}/{p.max_hp}" if p.max_hp else d["hp"]
            d["ability"], d["item"] = p.ability, p.item
            d["tera_type"] = (p.tera_type.name.lower() if p.tera_type else None) or (tera or {}).get(_norm(p.species))
            d["stats"] = p.stats
            d["level"] = p.level
            d["moves"] = [m.id for m in p.moves.values()]
        else:
            if p.ability: d["ability"] = p.ability
            if p.item and p.item != "unknown_item": d["item"] = p.item
            d["revealed_moves"] = [m.id for m in p.moves.values()]
            d["level"] = p.level
        return d

    @staticmethod
    def _move(m) -> dict:
        """Serialize a move defensively: some entries (e.g. locked/recharge pseudo-moves)
        lack fields in poke-env's data, and one KeyError must not break the tools."""
        def g(f, default):
            try:
                v = f()
                return default if v is None else v
            except Exception:
                return default
        acc = g(lambda: m.accuracy, 100)
        return {"id": m.id, "type": g(lambda: m.type.name.lower(), "unknown"),
                "category": g(lambda: m.category.name.lower(), "status"), "base_power": g(lambda: m.base_power, 0),
                "accuracy": 100 if acc is True else acc, "pp": g(lambda: m.current_pp, None), "priority": g(lambda: m.priority, 0)}

    def _new_log(self, b) -> list[str]:
        lines = ["|".join(ev[1:]) for ev in list(b._replay_data) if len(ev) > 1]
        new = lines[self.log_seen:]
        self.log_seen = len(lines)
        keep = ("move", "switch", "drag", "faint", "-damage", "-heal", "-immune", "-fail", "-miss",
                "-supereffective", "-resisted", "-crit", "-status", "-boost", "-unboost", "-weather",
                "-sidestart", "-terastallize", "-activate", "-ability", "-item", "-enditem", "turn", "win", "cant")
        return [l for l in new if l.split("|", 1)[0] in keep][-60:]

    def state(self, note: str = "") -> str:
        b = self._battle()
        if b is None:
            return "Battle has not started yet; call battle_state again."
        st = {"turn": b.turn, "finished": b.finished}
        tm = self._tera_map(b)
        if b.finished:
            st["result"] = "WON" if b.won else ("LOST" if b.lost else "TIE")
        else:
            st["your_active"] = self._mon(b.active_pokemon, True, tm) if b.active_pokemon else None
            st["opponent_active"] = self._mon(b.opponent_active_pokemon, False) if b.opponent_active_pokemon else None
            st["your_team"] = [self._mon(p, True, tm) | {"active": p.active} for p in b.team.values()]
            st["opponent_revealed_team"] = [self._mon(p, False) for p in b.opponent_team.values()]
            st["opponent_unrevealed_count"] = 6 - len(b.opponent_team)
            st["weather"] = [w.name.lower() for w in b.weather]
            st["fields"] = [f.name.lower() for f in b.fields]
            st["your_side"] = [s.name.lower() for s in b.side_conditions]
            st["opponent_side"] = [s.name.lower() for s in b.opponent_side_conditions]
            waiting = self.me.waiting.is_set()
            st["your_decision_needed"] = waiting
            if waiting:
                st["must_switch"] = bool(b.force_switch) if not isinstance(b.force_switch, list) else any(b.force_switch)
                st["available_moves"] = [self._move(m) for m in b.available_moves]
                st["available_switches"] = [p.species for p in b.available_switches]
                st["can_terastallize"] = bool(b.can_tera)
        st["log_since_last_decision"] = self._new_log(b)
        if note:
            st["note"] = note
        self.visible.write_text(json.dumps(st))
        with (self.run_dir / "visible_states.jsonl").open("a") as f:  # full trail for analysis
            f.write(json.dumps(st) + "\n")
        return json.dumps(st, separators=(",", ":"))

    # ----- tools -------------------------------------------------------------
    def tools(self):
        env = self

        async def act(order_fn, desc, args):
            if env.is_done():
                return env.text(env.state("The battle is over."))
            await env._wait_decision()
            b = env._battle()
            if not env.me.waiting.is_set():
                return env.text(env.state("No decision is pending right now."))
            order, err = order_fn(b)
            if err:
                env.invalid += 1
                r = env.state("INVALID: " + err)
                env.log_action(desc, args, "INVALID " + err)
                return env.text(r)
            if not env.me.decide(order):
                return env.text(env.state("No decision is pending right now."))
            env.actions += 1
            await asyncio.sleep(0.2)
            await env._wait_decision()
            r = env.state()
            env.log_action(desc, args, r[:600], turn=b.turn)
            return env.text(r)

        @tool("battle_state", "Show the current battle state (your team, what is revealed about the opponent, recent log).", {})
        async def battle_state(args):
            await env._wait_decision(timeout=30)
            return env.text(env.state())

        @tool("use_move", "Use one of your active Pokémon's available moves. Set tera=true to terastallize this turn (if allowed).",
              {"move": str, "tera": bool})
        async def use_move(args):
            def mk(b):
                mv = next((m for m in b.available_moves if _norm(m.id) == _norm(args.get("move", ""))), None)
                if mv is None:
                    if not b.available_moves:
                        return None, "you must switch now (no moves available)."
                    return None, f"'{args.get('move')}' is not available. Options: {[m.id for m in b.available_moves]}"
                tera = bool(args.get("tera"))
                if tera and not b.can_tera:
                    return None, "you cannot terastallize now."
                return env.me.create_order(mv, terastallize=tera), None
            return await act(mk, "use_move", args)

        @tool("switch", "Switch your active Pokémon to a benched one.", {"pokemon": str})
        async def switch(args):
            def mk(b):
                p = next((p for p in b.available_switches if _norm(p.species) == _norm(args.get("pokemon", ""))), None)
                if p is None:
                    return None, f"cannot switch to '{args.get('pokemon')}'. Options: {[p.species for p in b.available_switches]}"
                return env.me.create_order(p), None
            return await act(mk, "switch", args)

        return [battle_state, use_move, switch]

    # ----- scoring -----------------------------------------------------------
    def is_done(self):
        b = self._battle()
        return bool(b is not None and b.finished) or bool(self.task and self.task.done())

    def _wasted(self, b) -> dict:
        """Our moves that did nothing: immune / failed / missed status, read from the protocol log."""
        role = b.player_role  # 'p1' | 'p2'
        immune = failed = 0
        user = None
        for ev in [list(e) for e in list(b._replay_data)]:
            if True:
                kind = ev[1] if len(ev) > 1 else ""
                if kind == "move":
                    user = ev[2][:2] if len(ev) > 2 else None
                    if len(ev) > 5 and "[notarget]" in "|".join(ev):
                        failed += user == role
                elif kind in ("switch", "drag", "turn"):
                    user = None
                elif user == role and kind == "-immune" and len(ev) > 2 and not ev[2].startswith(role):
                    immune += 1; user = None
                elif user == role and kind == "-fail":
                    failed += 1; user = None
        return {"immune": immune, "failed": failed}

    def metrics(self):
        b = self._battle()
        if b is None:
            return {"finished": False, "win": False}
        w = self._wasted(b)
        mine = list(b.team.values())
        return {"finished": bool(b.finished), "win": bool(b.won), "turns": b.turn,
                "own_fainted": sum(p.fainted for p in mine),
                "opp_fainted": sum(p.fainted for p in b.opponent_team.values()),
                "own_hp_left": round(sum(p.current_hp_fraction for p in mine) / 6, 3),
                "wasted_immune": w["immune"], "wasted_failed": w["failed"],
                "wasted": w["immune"] + w["failed"], "invalid_choices": self.invalid,
                "decisions": self.actions, "forfeited_at_cap": self.forfeited, "battle_tag": b.battle_tag}

    def artifacts(self):
        return {f"replay_{i}": str(p) for i, p in enumerate(sorted(self.replays.glob("*.html")))}
