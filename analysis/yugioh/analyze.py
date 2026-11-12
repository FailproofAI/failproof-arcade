"""Yu-Gi-Oh! analysis: failure taxonomy from recorded decisions + per-arm summary tables.
  python3 analysis/yugioh/analyze.py failures <split> [arm]   -> analysis/yugioh/failures.csv
  python3 analysis/yugioh/analyze.py summary  <split>         -> markdown table on stdout
Scores come from results/*.json (engine-derived), never from the agent's text (R7).
A run is EXCLUDED if invalid (validity checks), if it has no engine result (crash / suspend), or if
its stop_reason is an error — counted and reported, never silently dropped.
"""
import csv, json, math, sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RES = REPO / "results" / "yugioh"


def runs(split, arm=None):
    for f in sorted((RES / split).glob(f"{arm or '*'}/*.json")):
        r = json.loads(f.read_text())
        yield f, r


def excluded(r):
    m, ep, v = r["metrics"], r["episode"], r["validity"]
    if not v["valid"]:
        return "invalid: " + "; ".join(v["problems"])
    if m.get("outcome") in (None, "no_result"):
        return "no engine result (crash/hang/suspend)"
    if str(ep.get("stop_reason", "")).startswith("error"):
        return ep["stop_reason"][:80]
    return None


def is_atk(c): return c.get("position") == "face-up attack"
def dval(c):
    p = c.get("position", "")
    if not p.startswith("face-up"): return None
    return c["atk"] if p == "face-up attack" else c["def"]


def classify(dec_path):
    """Failure events from decisions.jsonl. Same conditions the policies check, plus extra ones."""
    ev = Counter(); examples = defaultdict(list)
    last_attacker = None
    rows = [json.loads(l) for l in open(dec_path)] if dec_path.exists() else []
    for x in rows:
        opts = {o["id"]: o for o in x["options"]}
        pk = [opts[i] for i in x["picked"] if i in opts]
        acts = [o["action"] for o in pk]
        kind, t = x["kind"], x["turn"]
        st = x.get("state")  # present from the first policy batch onward
        if st and kind == "idle" and "end_turn" in acts and x["phase"] == "Main1" and any(o["action"] == "go_to_battle_phase" for o in x["options"]):
            atk = [c for c in st["me"]["monsters"] if is_atk(c) and not c.get("attacked_this_turn")]
            opp = st["opponent"]["monsters"]
            if atk:
                best = max(c.get("atk") or 0 for c in atk); vals = [dval(c) for c in opp]
                if not opp or (all(v is not None for v in vals) and any(v < best for v in vals)):
                    ev["skipped_winnable_battle"] += 1
        if kind == "battle":
            a = next((o for o in pk if o["action"] == "attack"), None)
            last_attacker = (a["card"], t) if a else None
            if "end_turn" in acts and any(o["action"] == "go_to_main_phase_2" for o in x["options"]):
                ev["skipped_main_phase_2"] += 1
        if kind == "select_card" and last_attacker and last_attacker[1] == t and pk and pk[0].get("card"):
            tgt = pk[0]["card"]; v = dval(tgt)
            if v is not None and v > (last_attacker[0].get("atk") or 0):
                ev["suicide_attack"] += 1
            last_attacker = None
        if kind == "idle" and "end_turn" in acts:
            if any(o["action"] == "normal_summon" for o in x["options"]):
                ev["ended_turn_with_normal_summon_unused"] += 1
            if any(o["action"] == "special_summon" and (o.get("card") or {}).get("location") == "Extra" for o in x["options"]):
                ev["ended_turn_with_extra_deck_summon_available"] += 1
            if x["phase"] == "Main1" and any(o["action"] == "go_to_battle_phase" for o in x["options"]):
                ev["skipped_battle_phase"] += 1
            if any(o["action"] == "activate" for o in x["options"]):
                ev["ended_turn_with_activations_available"] += 1
    return ev, len(rows)


def failures(split, arm=None):
    agg = Counter(); ex = defaultdict(list); n = 0
    for f, r in runs(split, arm):
        if excluded(r): continue
        n += 1
        ev, _ = classify(Path(r["run_dir"].replace("/arcade/repo", str(REPO))) / "decisions.jsonl")
        m = r["metrics"]
        if m.get("outcome") == "lose" and m.get("turns", 99) <= 2:
            ev["lost_before_own_second_turn"] += 1
        if m.get("invalid_choices"): ev["invalid_choice"] += m["invalid_choices"]
        if m.get("missed_lethal"): ev["missed_lethal"] += m["missed_lethal"]
        if m.get("surrendered_at_cap"): ev["hit_turn_cap"] += 1
        for k, v in ev.items():
            agg[k] += v
            if len(ex[k]) < 3: ex[k].append(r["spec"]["run_id"])
    out = REPO / "analysis" / "yugioh" / "failures.csv"
    with out.open("w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["failure_type", "count", "duels_scored", "example_run_ids"])
        for k, v in agg.most_common():
            w.writerow([k, v, n, " ".join(ex[k])])
    print(out.read_text())


def wilson(k, n, z=1.96):
    if n == 0: return (0, 0)
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c - h), min(1, c + h))


def summary(split):
    print(f"| arm | duels scored | excluded | wins | win rate (95% CI) | mean LP dealt | mean LP taken | mean turns | misplays/duel* | invalid choices/duel |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for arm in ("baseline", "policy"):
        ok, exc = [], []
        for f, r in runs(split, arm):
            (exc if excluded(r) else ok).append(r)
        n = len(ok); w = sum(r["metrics"]["win"] for r in ok)
        lo, hi = wilson(w, n)
        mean = lambda k: sum(r["metrics"].get(k, 0) or 0 for r in ok) / n if n else 0
        mis = 0
        for r in ok:
            ev, _ = classify(Path(r["run_dir"].replace("/arcade/repo", str(REPO))) / "decisions.jsonl")
            mis += sum(ev[k] for k in ("skipped_main_phase_2", "suicide_attack")) + r["metrics"].get("missed_lethal", 0)
        print(f"| {arm} | {n} | {len(exc)} | {w} | {w/n if n else 0:.0%} ({lo:.0%}–{hi:.0%}) | {mean('lp_dealt'):.0f} | {mean('lp_taken'):.0f} | {mean('turns'):.1f} | {mis/n if n else 0:.2f} | {mean('invalid_choices'):.2f} |")
    print("\n*misplays = suicide attacks + Battle→End skipping Main Phase 2 + missed public lethal.")


if __name__ == "__main__":
    cmd, split = sys.argv[1], sys.argv[2]
    arm = sys.argv[3] if len(sys.argv) > 3 else None
    failures(split, arm) if cmd == "failures" else summary(split)
