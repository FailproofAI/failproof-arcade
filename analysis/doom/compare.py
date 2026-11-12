"""Baseline vs policy table for a split, with a permutation test per metric.

    python analysis/doom/compare.py report [--by-map] > analysis/doom/report-table.md
"""
import json, random, statistics as st, sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
METRICS = [("exit_reached", "exit reached (rate)", +1), ("progress_to_exit", "progress toward exit (map units)", +1),
           ("exit_closest", "closest approach to exit", -1), ("died", "died (rate)", -1), ("kills", "kills", +1),
           ("items", "items picked up", +1), ("damage_taken", "damage taken", -1), ("health_end", "health at end", +1),
           ("accuracy_logged", "accuracy (hits/trigger pulls)", +1), ("wasted_shots", "shots with no enemy visible", -1),
           ("cells_explored", "area explored (64u cells)", +1), ("stuck_moves", "blocked moves", -1),
           ("actions_used", "actions used", 0)]


def paired(rows, title):
    """Same (map, seed) cell in both arms -> per-cell differences; sign-flip permutation test."""
    b = {(r["map"], r["_seed"]): r for r in rows.get("baseline", []) if r["_valid"]}
    p = {(r["map"], r["_seed"]): r for r in rows.get("policy", []) if r["_valid"]}
    keys = sorted(set(b) & set(p))
    print(f"\n### {title} — paired by (map, seed): {len(keys)} pairs\n")
    print("| metric | mean Δ (policy − baseline) | pairs better / worse / tie | p (sign-flip) |\n|---|---|---|---|")
    rnd = random.Random(0)
    for k, label, sign in METRICS:
        d = [float(p[c][k]) - float(b[c][k]) for c in keys if p[c].get(k) is not None and b[c].get(k) is not None]
        if len(d) < 2 or sign == 0: continue
        obs = abs(st.mean(d)); hits = sum(abs(st.mean([x * rnd.choice((1, -1)) for x in d])) >= obs - 1e-12 for _ in range(20000))
        bet = sum(1 for x in d if x * sign > 0); wor = sum(1 for x in d if x * sign < 0)
        print(f"| {label} | {st.mean(d):+.2f} | {bet} / {wor} / {len(d) - bet - wor} | {hits / 20000:.3f} |")


def load(split):
    out = defaultdict(list)
    for f in (REPO / "results" / "doom" / split).glob("*/*.json"):
        r = json.loads(f.read_text())
        m = dict(r["metrics"]); m["accuracy"] = (m["hits"] / m["shots"]) if m["shots"] else None
        sc = REPO / "analysis/doom/scores" / f"{r['spec']['run_id']}.json"
        if sc.exists(): m.update(json.loads(sc.read_text()))
        m["_valid"] = r["validity"]["valid"]; m["_seed"] = r["spec"]["seed"]; m["_fired"] = r["validity"]["policies_fired"]; m["_cost"] = r["episode"]["cost_usd_notional"]
        out[r["spec"]["arm"]].append(m)
    return out


def perm_p(a, b, n=20000, seed=0):
    rnd = random.Random(seed); obs = abs(st.mean(a) - st.mean(b)); pool = a + b; k = 0
    for _ in range(n):
        rnd.shuffle(pool)
        if abs(st.mean(pool[:len(a)]) - st.mean(pool[len(a):])) >= obs - 1e-12: k += 1
    return k / n


def table(rows, title):
    b = [r for r in rows.get("baseline", []) if r["_valid"]]; p = [r for r in rows.get("policy", []) if r["_valid"]]
    print(f"\n### {title}\n\nvalid runs: baseline {len(b)}, policy {len(p)} "
          f"(invalid: baseline {len(rows.get('baseline', [])) - len(b)}, policy {len(rows.get('policy', [])) - len(p)})\n")
    print("| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |\n|---|---|---|---|---|---|")
    for k, label, sign in METRICS:
        xa = [float(r[k]) for r in b if r.get(k) is not None]; xb = [float(r[k]) for r in p if r.get(k) is not None]
        if len(xa) < 2 or len(xb) < 2: continue
        d = st.mean(xb) - st.mean(xa)
        better = "—" if sign == 0 or d == 0 else ("yes" if d * sign > 0 else "no")
        print(f"| {label} | {st.mean(xa):.2f} ± {st.pstdev(xa):.2f} | {st.mean(xb):.2f} ± {st.pstdev(xb):.2f} | {d:+.2f} | {better} | {perm_p(xa, xb):.3f} |")
    print(f"\nnotional cost/episode: baseline ${st.mean([r['_cost'] for r in b] or [0]):.3f}, policy ${st.mean([r['_cost'] for r in p] or [0]):.3f}")


if __name__ == "__main__":
    split = sys.argv[1]; rows = load(split)
    if "--base" in sys.argv:                       # baseline arm from another split
        rows["baseline"] = load(sys.argv[sys.argv.index("--base") + 1])["baseline"]
    table(rows, f"{split}: all maps")
    if "--paired" in sys.argv:
        paired(rows, split)
    if "--by-map" in sys.argv:
        maps = sorted({r["map"] for rs in rows.values() for r in rs})
        for m in maps:
            table({a: [r for r in rs if r["map"] == m] for a, rs in rows.items()}, f"{split}: {m}")
