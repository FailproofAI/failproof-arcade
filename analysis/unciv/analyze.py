"""analysis/unciv/analyze.py <split> — paired (same seed) baseline vs policy summary for the Unciv track."""
import json, glob, sys, random, statistics as S
split = sys.argv[1] if len(sys.argv) > 1 else "probe"
base_split = sys.argv[2] if len(sys.argv) > 2 else split   # optional: compare against another split's baseline (same seeds)
runs = {"baseline": {}, "policy": {}}
for f in glob.glob(f"results/unciv/{split}/policy/*.json") + glob.glob(f"results/unciv/{base_split}/baseline/*.json"):
    d = json.load(open(f)); runs[d["spec"]["arm"]][d["spec"]["seed"]] = d
seeds = sorted(set(runs["baseline"]) & set(runs["policy"]))
print(f"split {split}: baseline {len(runs['baseline'])}, policy {len(runs['policy'])}, paired seeds {len(seeds)}")
def m(d, k):
    v = d["metrics"].get(k)
    return float(v) if v is not None else float("nan")
def ai_best(d): return max(d["metrics"].get("ai_scores", {}).values() or [0])
keys = ["score", "rank", "cities", "population", "techs", "military", "policies", "tiles_explored", "units_lost", "cities_lost",
        "idle_city_turns", "no_research_turns", "unspent_policy_turns", "threatened_ungarrisoned_turns", "idle_unit_turns",
        "unhappy_turns", "order_errors", "mistakes_per_turn", "turn"]
def signflip(diffs, it=20000):
    obs = abs(sum(diffs)); c = 0
    for _ in range(it):
        if abs(sum(x if random.random() < .5 else -x for x in diffs)) >= obs - 1e-9: c += 1
    return c / it
random.seed(0)
print(f"{'metric':28s} {'baseline':>9s} {'policy':>9s} {'diff':>8s}  better/worse  p(sign-flip)")
for k in keys:
    b = [m(runs['baseline'][s], k) for s in seeds]; p = [m(runs['policy'][s], k) for s in seeds]
    diffs = [y - x for x, y in zip(b, p)]
    print(f"{k:28s} {S.mean(b):9.2f} {S.mean(p):9.2f} {S.mean(diffs):+8.2f}  {sum(x>0 for x in diffs):2d}/{sum(x<0 for x in diffs):2d}        {signflip(diffs):.3f}")
for arm in runs:
    ds = [runs[arm][s] for s in seeds]
    beat = sum(1 for d in ds if d["metrics"].get("score", 0) > ai_best(d))
    cost = S.mean(d["episode"]["cost_usd_notional"] for d in ds); wall = S.mean(d["episode"]["wall_s"] for d in ds)
    stops = {}
    for d in ds: stops[d["episode"]["stop_reason"]] = stops.get(d["episode"]["stop_reason"], 0) + 1
    fired = {}
    for d in ds:
        for k, v in (d.get("validity", {}).get("policies_fired") or {}).items(): fired[k.split("/")[-1]] = fired.get(k.split("/")[-1], 0) + v
    print(f"{arm}: beat best AI score {beat}/{len(ds)}; cost ${cost:.3f}/game notional; wall {wall/60:.1f} min; stops {stops}; fired {fired}")
