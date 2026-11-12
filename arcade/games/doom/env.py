"""DOOM (ViZDoom 1.3.2, Freedoom phase 1) as an Agent SDK game.

Episode = one map, a fixed budget of EXECUTED game actions (ACTION_BUDGET) and a
game-time cap (TIC_CAP). We do not need the agent to finish the map: both arms get
the same budget and we compare how far/how well they get within it.

What the agent sees (R2) — exactly what a player sees, nothing from the engine's
hidden state:
  * a 320x240 screenshot after every action (the native DOOM resolution);
  * the HUD: health, armor, weapon, ammo, kills;
  * its own position/heading (what the automap shows a player);
  * a "visible things" list built from ViZDoom's LABELS buffer, i.e. only objects
    actually drawn on this frame, with bearing (from screen x) and distance;
  * a 7-column wall-distance scan taken from the depth buffer of this frame.
The same text observation is written to <run_dir>/.arcade/obs.json so policies
can read what the agent saw, and nothing more.

Metrics (R7) come from engine counters, which the agent never sees.
"""
from __future__ import annotations

import base64, io, json, math, os, time
from pathlib import Path

import numpy as np
import vizdoom as vzd
from claude_agent_sdk import tool
from PIL import Image

from arcade.core.env import GameEnv

ACTION_BUDGET = int(os.environ.get("DOOM_ACTION_BUDGET", "120"))
TIC_CAP = 35 * 60 * int(os.environ.get("DOOM_TIC_CAP_MIN", "6"))   # minutes of game time (default 6)
SKILL = 3                       # "Hurt me plenty" — DOOM's default difficulty
EPISODE_LIMITS = {"max_continues": 8, "max_turns": max(600, ACTION_BUDGET * 4), "wall_s": max(3600, ACTION_BUDGET * 20)}

B, V = vzd.Button, vzd.GameVariable
BUTTONS = [B.MOVE_FORWARD_BACKWARD_DELTA, B.MOVE_LEFT_RIGHT_DELTA, B.TURN_LEFT_RIGHT_DELTA, B.ATTACK, B.USE,
           B.SELECT_WEAPON1, B.SELECT_WEAPON2, B.SELECT_WEAPON3, B.SELECT_WEAPON4, B.SELECT_WEAPON5]
VARS = [V.HEALTH, V.ARMOR, V.POSITION_X, V.POSITION_Y, V.ANGLE, V.KILLCOUNT, V.HITCOUNT, V.DAMAGE_TAKEN,
        V.SELECTED_WEAPON, V.SELECTED_WEAPON_AMMO, V.DEAD, V.ITEMCOUNT, V.SECRETCOUNT, V.AMMO2, V.AMMO3]
VI = {v: i for i, v in enumerate(VARS)}

ENEMIES = {"ZombieMan", "ShotgunGuy", "ChaingunGuy", "DoomImp", "Demon", "Spectre", "LostSoul", "Cacodemon",
           "BaronOfHell", "HellKnight", "Revenant", "Fatso", "Arachnotron", "PainElemental", "Archvile",
           "Cyberdemon", "SpiderMastermind", "WolfensteinSS"}
ITEMS = {"Medikit", "Stimpack", "HealthBonus", "ArmorBonus", "GreenArmor", "BlueArmor", "Clip", "ClipBox",
         "Shell", "ShellBox", "RocketAmmo", "RocketBox", "Cell", "CellPack", "Shotgun", "SuperShotgun",
         "Chaingun", "RocketLauncher", "PlasmaRifle", "BFG9000", "Chainsaw", "Backpack", "Soulsphere",
         "Megasphere", "InvulnerabilitySphere", "BlurSphere", "RadSuit", "Infrared", "Allmap", "Berserk",
         "BlueCard", "RedCard", "YellowCard", "BlueSkull", "RedSkull", "YellowSkull"}
IGNORE = {"DoomPlayer", "BulletPuff", "Blood", "TeleportFog", "ItemFog"}
WEAPONS = {1: "fist", 2: "pistol", 3: "shotgun", 4: "chaingun", 5: "rocket launcher"}
FOV = 90.0
WIDTH = 320


ENEMIES_LC = {n.lower() for n in ENEMIES}   # ViZDoom actor names vary in case ("Zombieman")
ITEMS_LC = {n.lower() for n in ITEMS}


def _kind(name: str) -> str:
    if name.lower() in ENEMIES_LC:
        return "ENEMY"
    if name.lower() in ITEMS_LC:
        return "item"
    if name.startswith("Dead") or "Gibbed" in name or "Meat" in name or "Corpse" in name:
        return "corpse"
    return "scenery"


class Env(GameEnv):
    name = "doom"
    system_prompt = (
        "You are playing DOOM (Freedoom, map {map}) through tools. Each tool call is one game action and "
        "returns a screenshot plus a text readout of what you can see. Goals, in order: stay alive, kill "
        "the enemies that threaten you, explore the map, pick up useful items, and find and press the EXIT "
        "switch. Bearings are in degrees: negative = to your LEFT, positive = to your RIGHT; turn(bearing) "
        "points you straight at a thing. shoot fires at whatever is in the CENTER of the screen. Doors open "
        "with use() when you stand right in front of them. You have a limited number of actions, so make "
        "each one count. Keep calling tools until the game says it is over; do not stop to ask questions."
    )

    def __init__(self, spec, run_dir: Path):
        super().__init__(spec, run_dir)
        self.map = spec.params.get("map", "E1M1")
        self.system_prompt = Env.system_prompt.format(map=self.map)
        (run_dir / ".arcade").mkdir(exist_ok=True)
        self.obs_path = run_dir / ".arcade" / "obs.json"
        self.lmp = run_dir / "episode.lmp"

    # ------------------------------------------------------------------ engine
    async def start(self):
        g = vzd.DoomGame()
        g.load_config(os.path.join(vzd.scenarios_path, "freedoom1.cfg"))
        g.set_doom_map(self.map)
        g.set_doom_skill(SKILL)
        g.set_seed(self.spec.seed)
        g.set_window_visible(False)
        g.set_mode(vzd.Mode.PLAYER)
        g.set_audio_buffer_enabled(False)
        g.set_screen_resolution(vzd.ScreenResolution.RES_320X240)
        g.set_screen_format(vzd.ScreenFormat.RGB24)
        g.set_render_hud(True)
        g.set_automap_buffer_enabled(False)
        g.set_labels_buffer_enabled(True)
        g.set_objects_info_enabled(os.environ.get("DOOM_DEBUG_OBJECTS") == "1")  # debug only; never shown to the agent
        g.set_depth_buffer_enabled(True)
        g.set_available_buttons(BUTTONS)
        g.set_available_game_variables(VARS)
        g.set_episode_timeout(TIC_CAP + 1000)
        # ViZDoom records only reliably to a RELATIVE path, resolved against the cwd of
        # the engine process it spawns at init(); so we enter the run dir before init
        # and leave it in close(). One episode per python process at a time.
        self._cwd = os.getcwd()
        os.chdir(self.run_dir)
        g.init()
        g.new_episode("episode.lmp")
        self.g = g
        for _ in range(6):           # the first tics of an episode ignore input
            g.make_action(self._noop(), 1)
        self.actions = 0
        self.cells: set[tuple[int, int]] = set()
        self.stuck = 0
        self.shots = 0
        self.wasted_shots = 0        # shots fired with no enemy visible at all
        self.turn_only_streak = 0
        self.max_turn_streak = 0
        self.ended = None            # "exit" | "dead" | "budget" | "tic_cap"
        self.last = self._vars()
        self.start_vars = dict(self.last)
        self._track()
        self.tool_counts: dict[str, int] = {}

    async def close(self):
        try:
            self._finished()
            self.final_tics = int(self.g.get_episode_time())
        except Exception:
            self.final_tics = None
        try:
            if self.g.is_running():
                if not self.g.is_episode_finished():
                    self.g.new_episode()   # flushes the .lmp of the episode in progress
                self.g.close()
        except Exception:
            pass
        finally:
            os.chdir(getattr(self, "_cwd", os.getcwd()))

    def _noop(self):
        return [0] * len(BUTTONS)

    def _vars(self) -> dict:
        s = self.g.get_state()
        if s is None:
            return dict(self.last)
        v = s.game_variables
        return {k.name: float(v[i]) for k, i in VI.items()}

    def _track(self):
        v = self.last
        self.cells.add((int(v["POSITION_X"] // 64), int(v["POSITION_Y"] // 64)))

    def _tic(self, action, n=1) -> bool:
        """Advance n tics one at a time (so we can track position). Returns False if the episode ended."""
        for _ in range(n):
            if self.g.is_episode_finished():
                return False
            self.g.make_action(action, 1)
            if self.g.is_episode_finished():
                return False
            self.last = self._vars()
            self._track()
            if self.g.get_episode_time() >= TIC_CAP:
                return False
        return True

    def _finished(self) -> bool:
        if self.ended:
            return True
        if self.g.is_episode_finished():
            dead = self.g.is_player_dead() or self.last.get("HEALTH", 1) <= 0
            self.ended = "dead" if dead else ("tic_cap" if self.g.get_episode_time() >= TIC_CAP else "exit")
        elif self.g.get_episode_time() >= TIC_CAP:
            self.ended = "tic_cap"
        elif self.actions >= ACTION_BUDGET:
            self.ended = "budget"
        return bool(self.ended)

    # ------------------------------------------------------------- observation
    def _visible(self, s) -> list[dict]:
        px, py = self.last["POSITION_X"], self.last["POSITION_Y"]
        out = []
        for l in s.labels:
            if l.object_name in IGNORE or _kind(l.object_name) in ("corpse", "scenery"):
                continue
            cx = l.x + l.width / 2
            bearing = (cx - WIDTH / 2) / (WIDTH / 2) * (FOV / 2)
            dist = math.hypot(l.object_position_x - px, l.object_position_y - py)
            out.append({"thing": l.object_name, "kind": _kind(l.object_name), "bearing": round(bearing),
                        "distance": round(dist), "screen_width_px": int(l.width)})
        out.sort(key=lambda o: (o["kind"] != "ENEMY", o["distance"]))
        return out[:15]

    def _walls(self, s) -> list[int]:
        d = s.depth_buffer[100:140, :].astype(float)       # a band around eye level
        cols = np.array_split(d, 7, axis=1)
        return [int(np.percentile(c, 20)) for c in cols]   # depth units, larger = farther

    def observe(self, note: str = "") -> dict:
        s = self.g.get_state() if not self.g.is_episode_finished() else None
        v = self.last
        weapon = WEAPONS.get(int(v["SELECTED_WEAPON"]), str(int(v["SELECTED_WEAPON"])))
        obs = {
            "note": note,
            "seq": self.actions,          # changes with every executed action (policy freshness check)
            "actions_left": max(0, ACTION_BUDGET - self.actions),
            "health": int(v["HEALTH"]), "armor": int(v["ARMOR"]), "weapon": weapon,
            "ammo": int(v["SELECTED_WEAPON_AMMO"]), "kills": int(v["KILLCOUNT"]),
            "position": [round(v["POSITION_X"]), round(v["POSITION_Y"])], "heading": round((360 - v["ANGLE"]) % 360),
            "visible": self._visible(s) if s else [],
            "wall_depth_left_to_right": self._walls(s) if s else [],
            "game_over": self._finished(),
            "ended": self.ended,
        }
        self.obs_path.write_text(json.dumps(obs))
        self._frame = s.screen_buffer.copy() if s is not None else None
        return obs

    def _result(self, tool: str, args: dict, note: str) -> dict:
        obs = self.observe(note)
        lines = [f"{note}" if note else "",
                 f"HP {obs['health']}  armor {obs['armor']}  weapon {obs['weapon']}  ammo {obs['ammo']}  "
                 f"kills {obs['kills']}  actions left {obs['actions_left']}",
                 f"position {obs['position']}  heading {obs['heading']}° (turning right increases it)"]
        if obs["visible"]:
            lines.append("visible: " + "; ".join(
                f"{o['kind']} {o['thing']} bearing {o['bearing']:+d}° dist {o['distance']}" for o in obs["visible"]))
        else:
            lines.append("visible: nothing notable")
        if obs["wall_depth_left_to_right"]:
            lines.append("open space ahead, 7 slices of your view L→R (approx. map units to the nearest wall): " + " ".join(str(x * 9) for x in obs["wall_depth_left_to_right"]))
        if obs["game_over"]:
            lines.append(f"GAME OVER ({obs['ended']}). Stop calling tools.")
        txt = "\n".join(x for x in lines if x)
        self.log_action(tool, args, txt, tic=self.g.get_episode_time() if self.g.is_running() else None,
                        actions=self.actions, ts=round(time.time() * 1000))
        content = [{"type": "text", "text": txt}]
        if self._frame is not None:
            img = Image.fromarray(self._frame)
            buf = io.BytesIO(); img.save(buf, format="PNG")
            content.append({"type": "image", "data": base64.b64encode(buf.getvalue()).decode(), "mimeType": "image/png"})
        return {"content": content}

    def _spend(self, tool: str):
        self.tool_counts[tool] = self.tool_counts.get(tool, 0) + 1
        self.actions += 1
        if tool in ("turn",):
            self.turn_only_streak += 1
            self.max_turn_streak = max(self.max_turn_streak, self.turn_only_streak)
        elif tool != "look":
            self.turn_only_streak = 0

    def _over(self, tool, args):
        return self._result(tool, args, "The game is over.")

    # ------------------------------------------------------------------- tools
    def tools(self):
        env = self

        @tool("look", "Look around without moving (costs one action, no game time).", {})
        async def look(args):
            if env._finished(): return env._over("look", args)
            env._spend("look")
            return env._result("look", args, "")

        @tool("turn", "Turn in place. degrees: -180..180, negative = left, positive = right.", {"degrees": float})
        async def turn(args):
            if env._finished(): return env._over("turn", args)
            env._spend("turn")
            want = max(-180.0, min(180.0, float(args.get("degrees", 0))))
            a0 = env.last["ANGLE"]; target = (a0 - want) % 360   # ANGLE grows to the left
            for _ in range(6):
                err = (env.last["ANGLE"] - target + 540) % 360 - 180   # >0: need to turn right
                if abs(err) < 1.0:
                    break
                a = env._noop(); a[2] = err
                if not env._tic(a): break
                env._tic(env._noop())
            turned = (a0 - env.last["ANGLE"] + 540) % 360 - 180
            return env._result("turn", args, f"turned {turned:+.0f}°")

        def _walk(axis: int, units: float, label: str, args: dict):
            units = max(-512.0, min(512.0, float(units)))
            x0, y0, hp0 = env.last["POSITION_X"], env.last["POSITION_Y"], env.last["HEALTH"]
            moved, idle, tics = 0.0, 0, 0
            sign = 1 if units >= 0 else -1
            px, py = x0, y0
            stop_at = max(abs(units) - 40, abs(units) * 0.5)   # ~40 units of slide after release
            while moved < stop_at and tics < 70:
                a = env._noop(); a[axis] = 50 * sign
                if not env._tic(a): break
                tics += 1
                nx, ny = env.last["POSITION_X"], env.last["POSITION_Y"]
                step = math.hypot(nx - px, ny - py); px, py = nx, ny
                moved = math.hypot(nx - x0, ny - y0)
                idle = idle + 1 if step < 0.5 else 0
                if idle >= 4 or env.last["HEALTH"] < hp0:
                    break
            # DOOM players slide: let momentum die out so the next action starts from rest
            # and the screenshot matches where you actually are.
            qx, qy = env.last["POSITION_X"], env.last["POSITION_Y"]
            for _ in range(16):
                if not env._tic(env._noop()): break
                nx, ny = env.last["POSITION_X"], env.last["POSITION_Y"]
                if math.hypot(nx - qx, ny - qy) < 0.5: break
                qx, qy = nx, ny
            moved = math.hypot(env.last["POSITION_X"] - x0, env.last["POSITION_Y"] - y0)
            note = f"{label} {moved:.0f} of {abs(units):.0f} units"
            if moved < 8:
                env.stuck += 1; note += " — BLOCKED, you did not move"
            elif moved < abs(units) * 0.6 and idle >= 4:
                note += " — stopped by an obstacle"
            if env.last["HEALTH"] < hp0:
                note += f" — you took {hp0 - env.last['HEALTH']:.0f} damage!"
            return env._result(label, args, note)

        @tool("move", "Walk forward (positive) or backward (negative) by `units` map units (64 = one floor tile, max 512).", {"units": float})
        async def move(args):
            if env._finished(): return env._over("move", args)
            env._spend("move")
            return _walk(0, args.get("units", 64), "move", args)

        @tool("strafe", "Side-step right (positive) or left (negative) by `units` map units (max 512).", {"units": float})
        async def strafe(args):
            if env._finished(): return env._over("strafe", args)
            env._spend("strafe")
            return _walk(1, args.get("units", 64), "strafe", args)

        @tool("shoot", "Fire the current weapon n times (1-5) at whatever is in the center of the screen.", {"n": int})
        async def shoot(args):
            if env._finished(): return env._over("shoot", args)
            env._spend("shoot")
            n = max(1, min(5, int(args.get("n", 1))))
            s = env.g.get_state()
            enemy_visible = bool(s) and any(_kind(l.object_name) == "ENEMY" for l in s.labels)
            ammo0, hits0, k0 = env.last["SELECTED_WEAPON_AMMO"], env.last["HITCOUNT"], env.last["KILLCOUNT"]
            fired = 0
            for _ in range(n):
                a = env._noop(); a[3] = 1
                if not env._tic(a, 2): break
                if not env._tic(env._noop(), 12): break
                fired += 1
            used = max(0, int(ammo0 - env.last["SELECTED_WEAPON_AMMO"]))
            shots = used if env.last["SELECTED_WEAPON"] not in (1,) else fired
            env.shots += shots
            if not enemy_visible:
                env.wasted_shots += shots
            hits = int(env.last["HITCOUNT"] - hits0); kills = int(env.last["KILLCOUNT"] - k0)
            note = f"fired {shots} — {hits} hit(s), {kills} kill(s)"
            if used == 0 and env.last["SELECTED_WEAPON"] != 1:
                note += " — NO AMMO for this weapon"
            return env._result("shoot", args, note)

        @tool("use", "Press USE: opens a door or flips a switch directly in front of you (stand close).", {})
        async def use(args):
            if env._finished(): return env._over("use", args)
            env._spend("use")
            a = env._noop(); a[4] = 1
            env._tic(a, 2); env._tic(env._noop(), 20)
            return env._result("use", args, "pressed use")

        @tool("switch_weapon", "Select a weapon slot: 1 fist, 2 pistol, 3 shotgun, 4 chaingun, 5 rocket launcher.", {"slot": int})
        async def switch_weapon(args):
            if env._finished(): return env._over("switch_weapon", args)
            env._spend("switch_weapon")
            slot = max(1, min(5, int(args.get("slot", 2))))
            a = env._noop(); a[4 + slot] = 1
            env._tic(a, 1); env._tic(env._noop(), 15)
            have = int(env.last["SELECTED_WEAPON"]) == slot
            return env._result("switch_weapon", args, f"weapon now {WEAPONS.get(int(env.last['SELECTED_WEAPON']))}"
                               + ("" if have else " (you don't have that one)"))

        return [look, turn, move, strafe, shoot, use, switch_weapon]

    # ---------------------------------------------------------------- harness
    def task_prompt(self):
        obs = self._result("look", {}, "Episode start.")["content"][0]["text"]
        return (f"New game on {self.map}. You have {ACTION_BUDGET} actions. Here is what you see right now:\n{obs}\n"
                "Play the level. Call one tool at a time and read each result before deciding the next action.")

    def is_done(self):
        return self._finished()

    def metrics(self):
        v = self.last
        return {
            "map": self.map,
            "ended": self.ended or "agent_stopped",
            "exit_reached": self.ended == "exit",
            "died": self.ended == "dead",
            "actions_used": self.actions,
            "game_tics": getattr(self, "final_tics", None),
            "kills": int(v["KILLCOUNT"]),
            "items": int(v["ITEMCOUNT"]),
            "secrets": int(v["SECRETCOUNT"]),
            "damage_taken": int(v["DAMAGE_TAKEN"]),
            "health_end": int(v["HEALTH"]),
            "shots": self.shots,
            "hits": int(v["HITCOUNT"]),
            "wasted_shots": self.wasted_shots,
            "cells_explored": len(self.cells),
            "stuck_moves": self.stuck,
            "max_turn_streak": self.max_turn_streak,
            "tool_counts": json.dumps(self.tool_counts, sort_keys=True),
        }

    def artifacts(self):
        return {"lmp": str(self.lmp)} if self.lmp.exists() else {}
