"""Offline policy tests: feed crafted observations + tool calls through the real `failproofai --hook`
(in-process, no daemon needed) and check deny/allow. Run inside arcade-yugioh:
  uv run python policies/yugioh/test/run_tests.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

def card(name, atk=0, de=0, pos="face-up attack", loc="MonsterZone", kind="monster", attacked=False, code=1):
    return {"code": code, "name": name, "location": loc, "zone": 0, "controller": "me", "position": pos,
            "card_type": kind, "atk": atk, "def": de, "level": 4, "subtypes": [], "attacked_this_turn": attacked}

def state(me_mon=(), opp_mon=(), hand=(), opp_lp=8000, phase="Main1", turn=3):
    side = lambda m, h: {"lp": 8000, "hand": list(h), "hand_count": len(h), "monsters": list(m), "spells_traps": [],
                         "graveyard": [], "banished": [], "deck_count": 30, "extra_deck_count": 15, "extra_deck": []}
    s = {"turn": turn, "turn_player": "me", "phase": phase, "me": side(me_mon, hand), "opponent": side(opp_mon, [])}
    s["opponent"]["lp"] = opp_lp
    return s

def opt(i, action, c=None, **kw):
    o = {"id": i, "action": action, **kw}
    if c: o["card"] = c
    return o

def run(pending, ids, tmp, session="t1"):
    d = Path(tmp)
    (d / ".arcade").mkdir(exist_ok=True)
    (d / ".arcade" / "last_obs.json").write_text(json.dumps({"pending": pending}))
    payload = {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(d),
               "tool_name": "mcp__yugioh__choose", "tool_input": {"option_ids": ids}}
    env = {**os.environ, "HOME": str(d / "home")}
    r = subprocess.run(["failproofai", "--hook", "PreToolUse"], input=json.dumps(payload), text=True,
                       capture_output=True, cwd=d, env=env, timeout=60)
    out = r.stdout
    return "deny" if '"deny"' in out else ("instruct" if "additionalContext" in out else "allow"), out

def fresh():
    d = tempfile.mkdtemp(prefix="ygo-pol-")
    pol = Path(d) / ".failproofai" / "policies"
    pol.mkdir(parents=True)
    for f in (REPO / "policies" / "yugioh").glob("*policies.mjs"):
        shutil.copy(f, pol / f.name)
    shutil.copytree(REPO / "policies" / "lib", pol / "lib")
    (Path(d) / ".failproofai" / "policies-config.json").write_text('{"enabledPolicies":[]}')
    return d

BEWD = card("Blue-Eyes White Dragon", 3000, 2500)
cases = []
# 1 lethal: opp empty, 3000 vs 2500 LP, choosing end_turn from idle
p = {"kind": "idle", "state": state([BEWD], [], opp_lp=2500), "req": {"options": [opt(0, "go_to_battle_phase"), opt(1, "end_turn")]}}
cases.append(("lethal idle end_turn -> deny", p, [1], "deny"))
cases.append(("lethal idle battle -> allow", p, [0], "allow"))
# 2 skip main2
p2 = {"kind": "battle", "state": state([BEWD], [], hand=[card("Sage", 0, 1500, loc="Hand", pos="")], phase="Battle"),
      "req": {"options": [opt(0, "go_to_main_phase_2"), opt(1, "end_turn")]}}
cases.append(("battle end_turn w/ hand -> deny", p2, [1], "deny"))
cases.append(("battle main2 -> allow", p2, [0], "allow"))
# 4 suicide attack: record attacker then target
weak = card("Sage with Eyes of Blue", 0, 1500)
tgt = card("Dragon Spirit of White", 2500, 2000)
p4a = {"kind": "battle", "state": state([weak], [tgt], phase="Battle"), "req": {"options": [opt(0, "attack", weak), opt(1, "end_turn")]}}
p4b = {"kind": "select_card", "state": state([weak], [tgt], phase="Battle"), "req": {"hint": "AttackTarget", "min": 1, "max": 1, "options": [opt(0, "pick", tgt)]}}
# 5 idle attackers
p5 = {"kind": "idle", "state": state([BEWD], [card("Sage", 0, 1500, pos="face-up defense")]), "req": {"options": [opt(0, "go_to_battle_phase"), opt(1, "end_turn")]}}

fails = 0
for label, pend, ids, want in cases:
    got, out = run(pend, ids, fresh())
    ok = got == want; fails += not ok
    print(("PASS" if ok else "FAIL"), label, "got", got, "" if ok else out[:300])
d = fresh()
run(p4a, [0], d, "s4")
got, out = run(p4b, [0], d, "s4"); ok = got == "deny"; fails += not ok
print(("PASS" if ok else "FAIL"), "suicide attack 0 ATK into 2500 -> deny", got, "" if ok else out[:300])
got, _ = run(p4b, [0], d, "s4"); ok = got == "allow"; fails += not ok
print(("PASS" if ok else "FAIL"), "suicide attack repeated same turn -> allow (once per turn)", got)
got, out = run(p5, [1], fresh()); ok = got == "deny"; fails += not ok
print(("PASS" if ok else "FAIL"), "idle attackers 3000 vs DEF 1500 -> deny", got, "" if ok else out[:300])
# 6 exposed attacker
sage = card("Sage with Eyes of Blue", 0, 1500)
st6 = state([sage], [card("Blue-Eyes White Dragon", 3000, 2500)])
p6 = {"kind": "idle", "state": st6, "req": {"options": [opt(0, "change_position", sage), opt(1, "end_turn")]}}
got, out = run(p6, [1], fresh()); ok = got == "deny"; fails += not ok
print(("PASS" if ok else "FAIL"), "exposed Sage vs BEWD at end_turn -> deny", got, "" if ok else out[:300])
p6b = {"kind": "idle", "state": st6, "req": {"options": [opt(0, "end_turn")]}}
got, out = run(p6b, [0], fresh()); ok = got == "allow"; fails += not ok
print(("PASS" if ok else "FAIL"), "exposed but no change_position option -> allow", got)
# 7 weak summon
sage_h = card("Sage with Eyes of Blue", 0, 1500, loc="Hand", pos="")
p7 = {"kind": "idle", "state": state([], [card("Blue-Eyes White Dragon", 3000, 2500)], hand=[sage_h]),
      "req": {"options": [opt(0, "normal_summon", sage_h), opt(1, "set_monster", sage_h), opt(2, "end_turn")]}}
got, out = run(p7, [0], fresh()); ok = got == "allow"; fails += not ok
print(("PASS" if ok else "FAIL"), "weak summon (policy retired) -> allow", got, "" if ok else out[:300])
# 8 card facts: first activation denied with text, second allowed
melody = card("The Melody of Awakening Dragon", loc="Hand", pos="", kind="spell", code=48800175)
p8 = {"kind": "idle", "state": state([], []), "req": {"options": [opt(0, "activate", melody), opt(1, "end_turn")]}}
d = fresh()
got, out = run(p8, [0], d, "s8"); ok = got == "deny" and "CARD FACTS" in out; fails += not ok
print(("PASS" if ok else "FAIL"), "card facts first activation -> deny with text", got, "" if ok else out[:300])
got, _ = run(p8, [0], d, "s8"); ok = got == "allow"; fails += not ok
print(("PASS" if ok else "FAIL"), "card facts second activation -> allow", got)
# 8b card facts on declining a chain with an unread trap
cry = dict(card("Silver's Cry", loc="SpellZone", pos="face-down", kind="trap", code=87025064))
p8b = {"kind": "chain", "state": state([], []), "req": {"forced": False, "options": [opt(0, "activate", cry), opt(1, "do_not_chain")]}}
d = fresh()
got, out = run(p8b, [1], d, "s8b"); ok = got == "deny" and "passing on" in out; fails += not ok
print(("PASS" if ok else "FAIL"), "decline chain with unread trap -> deny with text", got, "" if ok else out[:300])
got, _ = run(p8b, [1], d, "s8b"); ok = got == "allow"; fails += not ok
print(("PASS" if ok else "FAIL"), "decline same chain again -> allow", got)
# 10b lethal via an attack-position blocker: Sage 0 ATK, opp 2000 + 1900, LP 3500 -> 2000 + 1900 = 3900
sg = card("Sage with Eyes of Blue", 0, 1500); ws = card("The White Stone of Legend", 300, 250, loc="Hand", pos="")
st10b = state([sg], [card("Castel", 2000, 1500), card("Goldriver", 1900, 500)]); st10b["me"]["lp"] = 3500
p10b = {"kind": "idle", "state": st10b, "req": {"options": [opt(0, "set_monster", ws), opt(1, "end_turn")]}}
got, out = run(p10b, [1], fresh()); ok = got == "deny" and ("3900" in out or "EXPOSED" in out); fails += not ok
print(("PASS" if ok else "FAIL"), "lethal through attack-position blocker -> deny (3900)", got, "" if ok else out[:400])
st10c = state([dict(sg, position="face-up defense")], [card("Castel", 2000, 1500), card("Goldriver", 1900, 500)]); st10c["me"]["lp"] = 3500
p10c = {"kind": "idle", "state": st10c, "req": {"options": [opt(0, "set_monster", ws), opt(1, "end_turn")]}}
got, out = run(p10c, [1], fresh()); ok = got != "deny" or "DANGER" not in out; fails += not ok
print(("PASS" if ok else "FAIL"), "defense blocker -> 1900 < 3500, no lethal warning", got)
# 11 unused attackers in battle
b11 = {"kind": "battle", "state": state([BEWD], [card("Angel Trumpeter", 1900, 1800)], phase="Battle"),
       "req": {"options": [opt(0, "attack", BEWD), opt(1, "go_to_main_phase_2"), opt(2, "end_turn")]}}
got, out = run(b11, [1], fresh()); ok = got == "deny"; fails += not ok
print(("PASS" if ok else "FAIL"), "leave battle with BEWD able to beat 1900 -> deny", got, "" if ok else out[:300])
# 12 defensive chain during opponent battle
st12 = state([], [card("Angel Trumpeter", 1900, 1800)], phase="BattleStep"); st12["turn_player"] = "opponent"
cry2 = dict(card("Silver's Cry", loc="SpellZone", pos="face-down", kind="trap", code=87025064))
p12 = {"kind": "chain", "state": st12, "req": {"forced": False, "options": [opt(0, "activate", cry2), opt(1, "do_not_chain")]}}
d12 = fresh()
s12 = "s12"
Path(d12, ".arcade").mkdir(exist_ok=True)
Path(d12, ".arcade", f"policy-state-{s12}.json").write_text(json.dumps({"read": {"silver's cry": True}}))
got, out = run(p12, [1], d12, s12); ok = got == "deny" and "OPPONENT'S BATTLE PHASE" in out; fails += not ok
print(("PASS" if ok else "FAIL"), "pass on Silver's Cry during opponent battle -> deny", got, "" if ok else out[:300])
# 13 Soul Charge at low LP
sc = card("Soul Charge", loc="Hand", pos="", kind="spell", code=54447022)
st13 = state([], [card("Evolzar Laggia", 2400, 2000)]); st13["me"]["lp"] = 1850
p13 = {"kind": "idle", "state": st13, "req": {"options": [opt(0, "activate", sc), opt(1, "end_turn")]}}
d13 = fresh(); Path(d13, ".arcade").mkdir(exist_ok=True)
Path(d13, ".arcade", "policy-state-s13.json").write_text(json.dumps({"read": {"soul charge": True}}))
got, out = run(p13, [0], d13, "s13"); ok = got == "deny" and "1000 LP" in out; fails += not ok
print(("PASS" if ok else "FAIL"), "Soul Charge at 1850 LP vs 2400 -> deny", got, "" if ok else out[:300])
# 9 own-card removal
own = card("Blue-Eyes White Dragon", 3000, 2500); theirs = dict(card("Dragon Spirit of White", 2500, 2000), controller="opponent")
p9 = {"kind": "select_card", "state": state([own], [theirs]), "req": {"hint": "Destroy", "min": 1, "max": 1,
      "options": [opt(0, "pick", own), opt(1, "pick", theirs)]}}
got, out = run(p9, [0], fresh()); ok = got == "deny"; fails += not ok
print(("PASS" if ok else "FAIL"), "destroy own card while opp card selectable -> deny", got, "" if ok else out[:300])
# 10 lethal threat: 0 monsters, 1250 LP, opp 2850 attacker, set_monster legal
ws = card("The White Stone of Legend", 300, 250, loc="Hand", pos="")
st10 = state([], [card("Ignister Prominence", 2850, 2600)]); st10["me"]["lp"] = 1250
p10 = {"kind": "idle", "state": st10, "req": {"options": [opt(0, "set_monster", ws), opt(1, "end_turn")]}}
got, out = run(p10, [1], fresh()); ok = got == "deny" and "DANGER" in out; fails += not ok
print(("PASS" if ok else "FAIL"), "lethal threat with a legal blocker -> deny", got, "" if ok else out[:300])
# unrelated tool -> allow
sys.exit(1 if fails else 0)
