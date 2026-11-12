"""taxonomy.py <split> — classify every decision of both arms into mistake types, using only what the
player saw (own cards, board, pot, price). Equity is computed vs a random hand and vs a strong range
(top 40% of starting hands, policies/lib/poker/preflop.json). Same code for both arms.
"""
import glob, json, random, sys
from collections import Counter, defaultdict

sys.path.insert(0, ".")
from arcade.games.poker import handeval as H

split = sys.argv[1] if len(sys.argv) > 1 else "probe"
PRE = json.load(open("policies/lib/poker/preflop.json"))
R = "23456789TJQKA"
INV = {R[i]: i for i in range(13)}
SU = {s: i for i, s in enumerate("dhsc")}


def parse(txt):
    return [INV[t[0]] + 13 * SU[t[1]] for t in txt.split()] if txt and txt != "-" else []


def cls(h):
    a, b = h
    hi, lo = max(a % 13, b % 13), min(a % 13, b % 13)
    if hi == lo:
        return R[hi] + R[lo]
    return R[hi] + R[lo] + ("s" if a // 13 == b // 13 else "o")


def eq_strong(hole, board, n=300, seed=0):
    rng = random.Random(seed)
    used = set(hole) | set(board)
    deck = [c for c in range(52) if c not in used]
    win = got = 0
    while got < n:
        d = rng.sample(deck, 2 + 5 - len(board))
        if PRE[cls(d[:2])]["top"] > 0.4:
            continue
        full = board + d[2:]
        a, b = H.best7(hole + full), H.best7(d[:2] + full)
        win += 1 if a > b else 0.5 if a == b else 0
        got += 1
    return win / n


rows = defaultdict(list)
for f in glob.glob(f"results/poker/{split}/*/*.json"):
    d = json.load(open(f))
    arm = d["spec"]["arm"]
    for l in open(d["artifacts"]["decisions"].replace("/arcade/repo/", "")):
        r = json.loads(l)
        hole, board = parse(r["hole"]), parse(r["board"])
        r["eq_strong"] = eq_strong(hole, board, seed=r["hand"] * 31 + len(board))
        r["pre_top"] = PRE[cls(hole)]["top"]
        rows[arm].append(r)


def classify(r):
    t = []
    a, call, need, er, es = r["action"], r["to_call"], r["pot_odds_needed"], r["equity_vs_random"], r["eq_strong"]
    st = r["street"]
    if a == "call" and call >= 40 and es < need - 0.10 and er < need:
        t.append("loose call (below the price vs any range)")
    if a == "fold" and call > 0 and er >= need + 0.15 and es >= need:
        t.append("tight fold (getting the price even vs a strong range)")
    if a == "check" and call == 0 and st != "preflop" and es >= 0.75:
        t.append("missed value (checked a very strong hand)")
    if a in ("raise", "allin") and er < 0.35 and st in ("turn", "river"):
        t.append("bluff-raise with a weak hand late")
    if st == "preflop" and a == "fold" and r["pre_top"] <= 0.25 and call <= 3 * 20:
        t.append("folded a top-25% hand to a small raise")
    if st == "preflop" and a == "call" and r["pre_top"] >= 0.8 and call >= 60:
        t.append("called a big raise with a bottom-20% hand")
    return t


print(f"## Decision taxonomy — split `{split}`\n")
print("| mistake type | baseline per 100 decisions | policy per 100 decisions |")
print("|---|---|---|")
cnt = {arm: Counter(x for r in rs for x in classify(r)) for arm, rs in rows.items()}
n = {arm: len(rs) for arm, rs in rows.items()}
types = sorted(set().union(*[c.keys() for c in cnt.values()]))
for t in types:
    print(f"| {t} | " + " | ".join(f"{100 * cnt.get(a, Counter())[t] / max(n.get(a, 1), 1):.2f} ({cnt.get(a, Counter())[t]})" for a in ("baseline", "policy")) + " |")
print(f"| decisions | {n.get('baseline', 0)} | {n.get('policy', 0)} |")
acts = {arm: Counter(r["action"] for r in rs) for arm, rs in rows.items()}
print("\nAction mix: " + "; ".join(f"{a}: " + ", ".join(f"{k} {100 * v / n[a]:.0f}%" for k, v in sorted(acts[a].items())) for a in acts))
