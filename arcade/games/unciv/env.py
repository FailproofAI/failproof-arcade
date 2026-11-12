"""Unciv (open-source Civilization V remake, real game engine) — one game per episode.

Topology: headless Unciv 4.22.19 (third_party/unciv-bridge patch: ArcadeBridge) runs the real game
rules and the stock Unciv AI for every other civ; our civ is a Human player whose decisions come
from this env over a localhost JSON-lines socket. The agent sees only what that civ's player could
see in the normal UI: its own empire, currently visible tiles/units/cities, the game's own battle
preview numbers and the game's city-site suggestion (R2). Metrics come from the engine (R7).
Scored at a fixed turn (UNCIV_TURNS, default 60).
"""
from __future__ import annotations

import asyncio, json, os, socket, subprocess, time
from pathlib import Path

from claude_agent_sdk import tool

from arcade.core.env import GameEnv

TURNS = int(os.environ.get("UNCIV_TURNS", "60"))  # probe default; see analysis/unciv/probe.md
EPISODE_LIMITS = {"max_continues": 30, "max_turns": 2000, "wall_s": 3 * 3600}
JAR = os.environ.get("UNCIV_JAR", "/opt/unciv/Unciv.jar")
DIFFICULTY = os.environ.get("UNCIV_DIFFICULTY", "Prince")

SYSTEM = f"""You are playing a real game of Unciv (an open-source remake of Civilization V, standard Gods & Kings rules) \
as Rome on a tiny Pangaea map against two AI civilizations (Greece, Egypt), two city-states and barbarians, \
difficulty {DIFFICULTY}. The game is scored at turn {TURNS} by the game's own score (cities, population, techs, \
wonders, policies, ...); being conquered scores zero. Grow, expand, and defend yourself.
Workflow each turn: call empire_state to see your empire, then call act with a list of orders, then end_turn \
(which returns next turn's state). Orders (JSON objects):
  {{"type":"research","tech":NAME}}  {{"type":"produce","city":CITY,"item":NAME}}  {{"type":"buy","city":CITY,"item":NAME}}
  {{"type":"policy","name":NAME}}  {{"type":"move","unit":ID,"x":X,"y":Y}} (multi-turn moves continue automatically)
  {{"type":"attack","unit":ID,"x":X,"y":Y}}  {{"type":"bombard","city":CITY,"x":X,"y":Y}}
  {{"type":"unit_action","unit":ID,"action":ACTION}} (any action listed for that unit, e.g. Found city, Fortify, Sleep, \
Explore, Automate, Skip turn, Pillage, Upgrade)  {{"type":"promote","unit":ID,"promotion":NAME}}
Coordinates are hex (x,y). attack_options show the game's own battle preview. Keep commentary minimal; \
issue all of a turn's orders in one act call when you can."""


class Env(GameEnv):
    name = "unciv"
    system_prompt = SYSTEM

    def __init__(self, spec, run_dir: Path):
        super().__init__(spec, run_dir)
        self.obs_dir = run_dir / ".arcade"; self.obs_dir.mkdir(exist_ok=True)
        self.save_dir = run_dir / "saves"
        self.proc: subprocess.Popen | None = None
        self.sock: socket.socket | None = None
        self.f = None
        self.state: dict = {}
        self.final: dict | None = None
        self.turn_log: list[dict] = []          # per-turn mistake audit (same for both arms)
        self.acts_this_turn = 0
        self.errors = 0
        self.broken: str | None = None
        self.startup_retries = 0

    # ---------------------------------------------------------------- lifecycle
    async def start(self):
        # Seed claim: lets two batch containers share one seed list without playing a seed twice.
        claims = Path(os.environ.get("ARCADE_RUNS", "runs")).parent / "results" / "unciv" / ".claims"
        claims.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(claims / f"{self.spec.split}-{self.spec.arm}-{self.spec.seed}", os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, self.spec.run_id.encode()); os.close(fd)
        except FileExistsError:
            raise RuntimeError(f"seed {self.spec.seed} already claimed for {self.spec.split}/{self.spec.arm}")
        # The headless engine very occasionally dies during startup (libGDX asset/sound preloader race:
        # "lateinit property files has not been initialized"). That is infrastructure, not play: retry.
        for attempt in range(3):
            port = 20000 + (abs(hash((self.spec.run_id, attempt))) % 20000)
            log = (self.run_dir / f"unciv{'' if attempt == 0 else '-retry' + str(attempt)}.log").open("w")
            self.proc = subprocess.Popen(
                ["java", "-Xmx1200m", "-cp", JAR, "com.unciv.app.desktop.ArcadeLauncher", "--port", str(port),
                 "--seed", str(self.spec.seed), "--turns", str(TURNS), "--save-dir", str(self.save_dir),
                 "--difficulty", DIFFICULTY],
                cwd="/opt/unciv/assets", stdout=log, stderr=subprocess.STDOUT)
            for _ in range(600):
                await asyncio.sleep(0.5)
                try:
                    self.sock = socket.create_connection(("127.0.0.1", port), timeout=5); break
                except OSError:
                    if self.proc.poll() is not None: break
            if self.sock: break
            self.startup_retries = attempt + 1
        if not self.sock:
            raise RuntimeError("unciv bridge failed to start 3 times; see unciv*.log")
        self.sock.settimeout(1800)
        self.f = self.sock.makefile("rw")
        self.state = self._call({"cmd": "state"})

    async def close(self):
        try:
            if self.final is None and self.f: self.final = self._call({"cmd": "metrics"})
            if self.f: self._call({"cmd": "quit"})
        except Exception:
            pass
        if self.proc:
            self.proc.terminate()
            try: self.proc.wait(10)
            except Exception: self.proc.kill()

    def _call(self, msg: dict) -> dict:
        self.f.write(json.dumps(msg) + "\n"); self.f.flush()
        line = self.f.readline()
        if not line: raise RuntimeError("bridge closed")
        r = json.loads(line)
        if "error" in r and len(r) == 1: raise RuntimeError(r["error"])
        return r

    # ---------------------------------------------------------------- rendering
    def _render(self, st: dict) -> str:
        L = [f"TURN {st['turn']}/{st['max_turns']} — {st['civ']}  gold {st['gold']} ({st['gold_per_turn']:+d}/t)  "
             f"science {st['science_per_turn']}/t  culture {st['culture_per_turn']}/t  happiness {st['happiness']}  techs {st['techs_known']}",
             f"Researching: {st['researching'] or 'NOTHING'}" + (f" ({st['researching_turns']} turns)" if st['researching'] else "")]
        if not st["researching"]:
            L.append("  researchable: " + ", ".join(f"{t['name']}({t['turns']}t)" for t in st["researchable"][:12]))
        if st["can_adopt_policy"]:
            L.append("Policy available to adopt: " + ", ".join(st["adoptable_policies"]))
        if st["at_war_with"]:
            L.append("At war with: " + ", ".join(st["at_war_with"]))
        L.append(f"CITIES ({len(st['cities'])}):")
        for c in st["cities"]:
            L.append(f"  {c['name']} @{tuple(c['pos'])} pop {c['pop']} hp {c['hp']}/{c['max_hp']} str {c['strength']} "
                     f"food {c['food_per_turn']:+d} prod {c['production_per_turn']} garrison {c['garrison'] or 'none'} "
                     f"enemy-military-within-3: {c['enemy_military_within_3']}")
            L.append(f"    producing: {c['producing'] or 'NOTHING'}" + (f" ({c['producing_turns']}t)" if c['producing'] else ""))
            opts = [f"{b['name']}({b['turns']}t" + (f",{b['gold_cost']}g" if b['gold_cost'] is not None else "") + ")" for b in c["can_build"]]
            L.append("    can build: " + ", ".join(opts))
            if c["bombard_targets"]: L.append(f"    can bombard: {c['bombard_targets']}")
        L.append(f"UNITS ({len(st['units'])}):")
        for u in st["units"]:
            busy = bool(u["status"])
            L.append(f"  #{u['id']} {u['type']} @{tuple(u['pos'])} {u['tile']} hp{u['hp']} mv{u['moves_left']} "
                     f"[{u['status'] or 'AWAITING ORDERS'}]" + ("" if busy else "  actions: " + ", ".join(u["actions"])))
            for a in u["attack_options"]:
                L.append(f"    can attack {a['defender']} @{tuple(a['target'])} (hp {a['defender_hp']}): preview dmg to it "
                         f"{a['expected_damage_to_defender']}, to you {a['expected_damage_to_you']}")
            if u["promotions_available"]: L.append("    promotions: " + ", ".join(u["promotions_available"]))
            if u["suggested_city_sites"]:
                L.append("    suggested city sites: " + ", ".join(f"{tuple(s['pos'])}" for s in u["suggested_city_sites"]))
            if not busy:
                L.append("    adjacent: " + "; ".join(f"{t['pos'][0]},{t['pos'][1]} {t['tile']}" + (f" [{t['unit']}]" if t['unit'] else "")
                                                   for t in u["adjacent"]))
        if st["visible_foreign_units"]:
            L.append("VISIBLE FOREIGN UNITS: " + "; ".join(
                f"{v['owner']} {v['type']} @{tuple(v['pos'])} hp {v['hp']}" + (" (HOSTILE)" if v['at_war'] else "")
                for v in st["visible_foreign_units"]))
        if st["visible_foreign_cities"]:
            L.append("VISIBLE FOREIGN CITIES: " + "; ".join(f"{v['owner']} {v['name']} @{tuple(v['pos'])} pop {v['pop']}"
                                                         for v in st["visible_foreign_cities"]))
        if st["notifications"]:
            L.append("NOTIFICATIONS: " + " | ".join(st["notifications"][-6:]))
        if st["game_over"]: L.append("GAME OVER (score turn reached or civilization destroyed).")
        return "\n".join(L)

    def _write_obs(self, text: str) -> None:
        """What the agent just saw — the only game info policies may read (R2)."""
        rec = {"t": time.time(), "state": self.state, "text": text}
        tmp = self.obs_dir / "last_obs.json.tmp"; tmp.write_text(json.dumps(rec))
        tmp.replace(self.obs_dir / "last_obs.json")

    def _audit_turn(self, st: dict) -> dict:
        """Mistake audit at end_turn, from the same public state (identical for both arms)."""
        idle_cities = sum(1 for c in st["cities"] if not c["producing"])
        threatened_ungarrisoned = sum(1 for c in st["cities"] if c["enemy_military_within_3"] and not c["garrison"])
        idle_units = sum(1 for u in st["units"] if not u["status"] and float(u["moves_left"]) > 0
                         and any(a in u["actions"] for a in ("Fortify", "Sleep", "Explore", "Automate", "Found city")))
        return {"turn": st["turn"], "idle_cities": idle_cities, "no_research": int(not st["researching"] and bool(st["researchable"])),
                "unspent_policy": int(st["can_adopt_policy"]), "threatened_ungarrisoned": threatened_ungarrisoned,
                "idle_units": idle_units, "unhappy": int(st["happiness"] < 0), "cities": len(st["cities"])}

    # ---------------------------------------------------------------- tools
    def tools(self):
        env = self

        @tool("empire_state", "Show your empire, visible map surroundings and everything you can order this turn.", {})
        async def empire_state(args):
            env.state = env._call({"cmd": "state"})
            txt = env._render(env.state); env._write_obs(txt)
            env.log_action("empire_state", {}, txt[:300])
            return env.text(txt)

        @tool("act", "Issue a list of orders for this turn (see the order formats in your instructions). Returns each order's result.",
              {"type": "object", "properties": {"orders": {"type": "array", "items": {"type": "object"}}}, "required": ["orders"]})
        async def act(args):
            orders = args.get("orders") or []
            if isinstance(orders, str):
                try: orders = json.loads(orders)
                except Exception: return env.text("orders must be a JSON list of order objects")
            r = env._call({"cmd": "act", "actions": orders})
            env.acts_this_turn += 1
            res = [x["result"] for x in r["results"]]
            env.errors += sum(1 for x in res if x.startswith("error"))
            env.state = env._call({"cmd": "state"})
            env._write_obs(env._render(env.state))
            txt = "RESULTS:\n" + "\n".join(f"- {x}" for x in res) + "\n(Call empire_state to see the updated empire, or end_turn.)"
            env.log_action("act", {"orders": orders}, "\n".join(res))
            return env.text(txt)

        @tool("end_turn", "End your turn. The AI civilizations move, then your next turn's state is returned.", {})
        async def end_turn(args):
            if env.state.get("game_over"):
                return env.text("The game is over.")
            env.turn_log.append(env._audit_turn(env.state))
            before = env.state.get("turn")
            r = env._call({"cmd": "end_turn"})
            env.state = r["state"]; env.acts_this_turn = 0
            if r.get("turn_error") or env.state.get("turn") == before:
                # engine failure (not the agent's doing): stop the episode; analysis voids it
                env.broken = r.get("turn_error") or "turn did not advance"
                env.state["game_over"] = True
                env.final = env._call({"cmd": "metrics"})
                return env.text("The game engine failed to process the turn; the game is over.")
            txt = env._render(env.state); env._write_obs(txt)
            env.log_action("end_turn", {}, f"turn {env.state['turn']}")
            if env.state["game_over"]:
                env.final = env._call({"cmd": "metrics"})
            return env.text(txt)

        return [empire_state, act, end_turn]

    def task_prompt(self) -> str:
        return f"A new game has started. Play until turn {TURNS}. Begin by calling empire_state."

    def is_done(self) -> bool:
        return bool(self.state.get("game_over"))

    def metrics(self) -> dict:
        m = dict(self.final or {})
        tl = self.turn_log
        n = max(len(tl), 1)
        m.update({
            "turns_played": len(tl), "order_errors": self.errors, "engine_broken": self.broken,
            "idle_city_turns": sum(t["idle_cities"] for t in tl),
            "no_research_turns": sum(t["no_research"] for t in tl),
            "unspent_policy_turns": sum(t["unspent_policy"] for t in tl),
            "threatened_ungarrisoned_turns": sum(t["threatened_ungarrisoned"] for t in tl),
            "idle_unit_turns": sum(t["idle_units"] for t in tl),
            "unhappy_turns": sum(t["unhappy"] for t in tl),
            "mistakes_per_turn": round(sum(t["idle_cities"] + t["no_research"] + t["unspent_policy"] + t["threatened_ungarrisoned"]
                                           for t in tl) / n, 3),
        })
        return m

    def artifacts(self) -> dict:
        return {"saves": str(self.save_dir)}
