"""analyze.py <split> — duplicate-poker summary for both arms.

Per arm: bb/100 over all hands (95% CI by bootstrap over duplicate decks), mistake rates.
Paired: for each deck seed played by both arms (both seat orders), policy minus baseline.
"""
import glob, json, random, statistics as S, sys
from collections import defaultdict

split = sys.argv[1] if len(sys.argv) > 1 else "probe"
BB = 20


def load(arm):
    # One session per (deck, seat). A re-run batch replayed 12 already-scored policy cells;
    # keep the FIRST-played copy (file names carry the start time) so the choice never depends on results.
    out, seen = [], set()
    for f in sorted(glob.glob(f"results/poker/{split}/{arm}/*.json")):
        d = json.load(open(f))
        m = d["metrics"]
        if not d.get("validity", {}).get("valid", True):
            continue
        if m.get("done_reason") not in ("hand_cap", "bust"):
            continue
        if (m["deck_seed"], m["swap"]) in seen:
            continue
        seen.add((m["deck_seed"], m["swap"]))
        out.append(m)
    return out


def boot(xs, f, n=4000, seed=7):
    r = random.Random(seed)
    v = sorted(f([r.choice(xs) for _ in xs]) for _ in range(n))
    return v[int(0.025 * n)], v[int(0.975 * n)]


def by_deck(ms):
    d = defaultdict(dict)
    for m in ms:
        d[m["deck_seed"]][m["swap"]] = m
    return d


def bb100(ms):
    h = sum(m["hands_played"] for m in ms)
    return 100 * sum(m["net_chips"] for m in ms) / BB / h if h else 0.0


KEYS = ["call_without_odds", "folded_strong", "fold_when_free", "oversized_raise", "allin_preflop", "invalid_actions"]
res = {}
print(f"## Poker duplicate summary — split `{split}`\n")
print("| arm | sessions | hands | bb/100 | 95% CI (by deck) | busts | " + " | ".join(f"{k}/100 dec" for k in KEYS) + " |")
print("|---|---|---|---|---|---|" + "---|" * len(KEYS))
for arm in ("baseline", "policy"):
    ms = load(arm)
    if not ms:
        continue
    decks = [list(v.values()) for v in by_deck(ms).values()]
    lo, hi = boot(decks, lambda ds: bb100([m for d in ds for m in d])) if len(decks) > 1 else (0, 0)
    dec = sum(m["decisions"] for m in ms) or 1
    rates = [100 * sum(m[k] for m in ms) / dec for k in KEYS]
    res[arm] = ms
    print(f"| {arm} | {len(ms)} | {sum(m['hands_played'] for m in ms)} | {bb100(ms):+.1f} | {lo:+.1f} … {hi:+.1f} | "
          f"{sum(1 for m in ms if m.get('busted'))} | " + " | ".join(f"{r:.2f}" for r in rates) + " |")

if len(res) == 2:
    db, dp = by_deck(res["baseline"]), by_deck(res["policy"])
    diffs = []
    for s in sorted(set(db) & set(dp)):
        if len(db[s]) == 2 and len(dp[s]) == 2:
            diffs.append(bb100(list(dp[s].values())) - bb100(list(db[s].values())))
    if len(diffs) > 1:
        lo, hi = boot(diffs, S.mean)
        print(f"\nPaired by deck (complete duplicate pairs in both arms: {len(diffs)}): policy − baseline = "
              f"{S.mean(diffs):+.1f} bb/100 (95% CI {lo:+.1f} … {hi:+.1f}); decks where policy did better: "
              f"{sum(d > 0 for d in diffs)}/{len(diffs)}")
