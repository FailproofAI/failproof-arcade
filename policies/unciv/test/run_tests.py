"""Offline Unciv policy tests through the real `failproofai --hook` (in-process). Run inside arcade-unciv:
  uv run python policies/unciv/test/run_tests.py"""
import copy, json, os, shutil, subprocess, tempfile
from pathlib import Path
REPO = Path(__file__).resolve().parents[3]

def fresh():
    d = tempfile.mkdtemp(prefix="unciv-pol-"); pol = Path(d) / ".failproofai" / "policies"; pol.mkdir(parents=True)
    for f in (REPO / "policies" / "unciv").glob("*policies.mjs"): shutil.copy(f, pol / f.name)
    shutil.copytree(REPO / "policies" / "lib", pol / "lib")
    (Path(d) / ".failproofai" / "policies-config.json").write_text('{"enabledPolicies":[]}')
    return d

def run(st, tool, tin, d=None):
    d = Path(d or fresh()); (d / ".arcade").mkdir(exist_ok=True)
    (d / ".arcade" / "last_obs.json").write_text(json.dumps({"state": st}))
    payload = {"hook_event_name": "PreToolUse", "session_id": "t", "cwd": str(d), "tool_name": f"mcp__unciv__{tool}", "tool_input": tin}
    r = subprocess.run(["failproofai", "--hook", "PreToolUse"], input=json.dumps(payload), text=True, capture_output=True,
                       cwd=d, env={**os.environ, "HOME": str(d / "home")}, timeout=60)
    return ("deny" if '"deny"' in r.stdout else "allow"), r.stdout

def city(name, pos, producing="Warrior", garrison="Warrior", builds=None):
    return {"name": name, "pos": pos, "pop": 3, "hp": 200, "max_hp": 200, "strength": 10, "producing": producing, "producing_turns": 3,
            "queue": [producing] if producing else [], "food_per_turn": 2, "production_per_turn": 4, "garrison": garrison,
            "enemy_military_within_3": 0, "bombard_targets": [],
            "can_build": builds or [{"name": "Settler", "kind": "unit", "turns": 8, "gold_cost": 300}, {"name": "Shrine", "kind": "building", "turns": 5, "gold_cost": 120}]}

def unit(i, typ, pos, military=False, moves="2.0", status=None, tile="Plains", sites=None, actions=None):
    return {"id": i, "type": typ, "pos": pos, "tile": tile, "hp": 100, "moves_left": moves, "strength": 8 if military else 0, "ranged": 0,
            "military": military, "status": status, "actions": actions or [], "promotions_available": [], "attack_options": [],
            "adjacent": [], "suggested_city_sites": sites or []}

def base(turn=12):
    return {"turn": turn, "max_turns": 60, "civ": "Rome", "gold": 50, "gold_per_turn": 3, "science_per_turn": 5, "culture_per_turn": 2,
            "happiness": 5, "researching": "Pottery", "researching_turns": "3", "techs_known": 3, "researchable": [{"name": "Writing", "turns": "5"}],
            "can_adopt_policy": False, "adoptable_policies": [], "at_war_with": [], "cities": [city("Rome", [0, 0])],
            "units": [unit(5, "Warrior", [0, 0], military=True, status="fortified")], "visible_foreign_units": [], "visible_foreign_cities": [],
            "notifications": [], "game_over": False}

cases = []
s = base(13); cases.append(("clean end_turn -> allow", s, "end_turn", {}, "allow"))
s = base(); s["cities"][0]["producing"] = None; cases.append(("idle city -> deny", s, "end_turn", {}, "deny"))
s = base(13); s["visible_foreign_cities"] = [{"owner": "Greece", "name": "Athens", "pos": [8, 0], "pop": 4, "hp": 200, "at_war": False}]
cases.append(("expansion: off-cycle turn -> allow", s, "end_turn", {}, "allow"))
s = base(12); cases.append(("expansion: no settler, turn 12 -> deny", s, "end_turn", {}, "deny"))
s = base(12); s["units"].append(unit(9, "Settler", [3, 3], status="moving to (5,5)")); cases.append(("expansion: settler on map -> allow", s, "end_turn", {}, "allow"))
s = base(52); cases.append(("expansion: after turn 50 -> allow", s, "end_turn", {}, "allow"))
# settle check
s = base(13); s["units"].append(unit(9, "Settler", [2, 1], sites=[{"pos": [5, 2], "score": 160}]))
cases.append(("found city 2 tiles from Rome -> deny", s, "act", {"orders": [{"type": "unit_action", "unit": 9, "action": "Found city"}]}, "deny"))
s = base(13); s["units"].append(unit(9, "Settler", [5, 2]))
cases.append(("found city legal site -> allow", s, "act", {"orders": [{"type": "unit_action", "unit": 9, "action": "Found city"}]}, "allow"))
s = base(13); s["units"].append(unit(9, "Settler", [5, 2], moves="0.0"))
cases.append(("found city no moves -> deny", s, "act", {"orders": [{"type": "unit_action", "unit": 9, "action": "Found city"}]}, "deny"))
# civilian danger
s = base(13); s["units"].append(unit(9, "Settler", [3, 0])); s["visible_foreign_units"] = [{"owner": "Barbarians", "type": "Brute", "pos": [6, 0], "hp": 100, "strength": 8, "ranged": 0, "at_war": True}]
cases.append(("settler to 1 tile from barbarian -> deny", s, "act", {"orders": [{"type": "move", "unit": 9, "x": 5, "y": 0}]}, "deny"))
cases.append(("settler far from barbarian -> allow", s, "act", {"orders": [{"type": "move", "unit": 9, "x": 2, "y": 0}]}, "allow"))
s2 = copy.deepcopy(s); s2["units"].append(unit(7, "Warrior", [5, 0], military=True))
cases.append(("settler to escorted tile -> allow", s2, "act", {"orders": [{"type": "move", "unit": 9, "x": 5, "y": 0}]}, "allow"))
fails = 0
for label, st, tool, tin, want in cases:
    got, out = run(st, tool, tin); ok = got == want; fails += not ok
    print(("PASS" if ok else "FAIL"), label, "" if ok else out[:400])
# once-per-turn: second identical end_turn goes through
d = fresh(); st = base(13); st["cities"][0]["producing"] = None
a, _ = run(st, "end_turn", {}, d); b, _ = run(st, "end_turn", {}, d)
ok = (a, b) == ("deny", "allow"); fails += not ok; print(("PASS" if ok else "FAIL"), "repeat end_turn goes through", a, b)
print(f"{len(cases) + 1 - fails}/{len(cases) + 1} PASS"); raise SystemExit(1 if fails else 0)
