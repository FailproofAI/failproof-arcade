"""Print a compact turn trace of every LOST duel in a split/arm: main/battle choices, the board left at end of
turn, LP swings, and failproofai firings. Used to decide the next policy.
  python3 analysis/yugioh/review_losses.py <split> <arm> [--all]"""
import json, re, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
split, arm = sys.argv[1], sys.argv[2]
show_all = "--all" in sys.argv
for f in sorted((REPO / "results" / "yugioh" / split / arm).glob("*.json")):
    r = json.loads(f.read_text()); m = r["metrics"]
    if m.get("win") and not show_all:
        continue
    d = Path(r["run_dir"].replace("/arcade/repo", str(REPO)))
    print(f"=== {r['spec']['run_id'][-8:]} {m['outcome']} turns={m.get('turns')} LP me/opp={m.get('my_lp')}/{m.get('opp_lp')} first={m['went_first']} fired={r['validity']['policies_fired']}")
    fires = {}
    turn = 0
    for line in open(d / "agent.jsonl"):
        e = json.loads(line)
        if e["kind"] == "tool_result":
            mm = re.search(r"TURN (\d+)", e["text"]); turn = int(mm.group(1)) if mm else turn
            if e.get("blocked"):
                txt = re.sub(r".*because: ", "", e["text"])[:110]
                fires.setdefault(turn, []).append(txt)
    last_turn = None
    for x in (json.loads(l) for l in open(d / "decisions.jsonl")):
        if x["kind"] not in ("idle", "battle", "select_card", "chain", "effect_yn"):
            continue
        if x["kind"] in ("chain", "effect_yn", "select_card") and not show_all:
            continue
        t = x["turn"]
        if t != last_turn:
            for fz in fires.get(t, []):
                print(f"     [failproofai t{t}] {fz}")
            last_turn = t
        opts = {o["id"]: o for o in x["options"]}
        pk = [opts[i] for i in x["picked"] if i in opts]
        s = f"  t{t:<2} {x['phase']:<11} LP{x['lp']} {', '.join(o['action'] + ':' + (o.get('card') or {}).get('name', '')[:24] for o in pk)}"
        st = x.get("state")
        if st and pk and pk[0]["action"] == "end_turn":
            mine = ", ".join(f"{c['name'][:20]}({(c.get('position') or '')[:12]} {c.get('atk')})" for c in st["me"]["monsters"])
            theirs = ", ".join(f"{c['name'][:20]}({(c.get('position') or '')[:12]} {c.get('atk')})" for c in st["opponent"]["monsters"])
            sts = ", ".join(c["name"][:18] for c in st["me"]["spells_traps"])
            s += f"\n        board: me[{mine}] st[{sts}] | opp[{theirs}] opp_st={len(st['opponent']['spells_traps'])} | hand={[c['name'][:18] for c in st['me']['hand']]}"
        print(s)
