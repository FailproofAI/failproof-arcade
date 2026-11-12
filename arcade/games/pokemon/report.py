"""Independent scorer + summary for the Pokémon track.

    python -m arcade.games.pokemon.report <split> [--md out.md]

R7: win/loss and turns are re-derived from the saved replay HTML (the server's own
protocol log), not from env.metrics(); a disagreement is flagged.
"""
from __future__ import annotations
import glob, json, math, re, sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c - h), min(1, c + h))


def from_replay(res: dict):
    arts = [v for k, v in res.get("artifacts", {}).items() if k.startswith("replay")]
    for a in arts:
        p = Path(a.replace("/arcade/repo", str(REPO)))
        if not p.exists():
            continue
        log = p.read_text(errors="replace")
        win = re.findall(r"^\|win\|(.+)$", log, re.M)
        turns = re.findall(r"^\|turn\|(\d+)$", log, re.M)
        agent = re.search(r"arcAgent[0-9a-f]{8}", p.name)
        return {"win": bool(win and agent and win[-1].strip() == agent.group(0)),
                "finished": bool(win) or "|tie" in log, "turns": int(turns[-1]) if turns else 0}
    return None


def boot_diff(a, b, iters=4000, seed=7):
    """95% bootstrap CI for mean(b) - mean(a)."""
    import random
    if not a or not b:
        return (0.0, 0.0)
    r = random.Random(seed)
    ds = sorted(sum(r.choice(b) for _ in b) / len(b) - sum(r.choice(a) for _ in a) / len(a) for _ in range(iters))
    return (ds[int(0.025 * iters)], ds[int(0.975 * iters)])


def interrupted(r: dict) -> str | None:
    """An episode that errored, hit the wall clock, or ended with the battle unfinished is
    not scored (it may have died across a host suspend); it is re-run instead."""
    ep, m = r.get("episode", {}), r.get("metrics", {})
    if ep.get("stop_reason") != "done":
        return f"interrupted: {ep.get('stop_reason')}"
    if not m.get("finished"):
        return "interrupted: battle unfinished"
    return None


def load(split: str):
    rows = []
    for f in sorted(glob.glob(str(REPO / "results" / "pokemon" / split / "*" / "*.json"))):
        r = json.loads(Path(f).read_text())
        r["_file"] = f
        r["_indep"] = from_replay(r)
        why = interrupted(r)
        if why:
            r["validity"] = {**r["validity"], "valid": False, "problems": r["validity"]["problems"] + [why]}
        rows.append(r)
    return rows


def summarize(split: str) -> str:
    rows = load(split)
    out = [f"### Pokémon — split `{split}`", "",
           "| arm | battles (valid/total) | win rate | 95% CI | mean turns | wasted/battle | invalid choices/battle | stopped early | scorer mismatches |",
           "|---|---|---|---|---|---|---|---|---|"]
    fired_all = {}
    for arm in ("baseline", "policy", "sham"):
        rs = [r for r in rows if r["spec"]["arm"] == arm]
        if not rs:
            continue
        valid = [r for r in rs if r["validity"]["valid"]]
        mism = sum(1 for r in valid if r["_indep"] and r["_indep"]["win"] != r["metrics"].get("win"))
        # Scored from the independent replay parse where available; unfinished = loss.
        wins = sum(1 for r in valid if (r["_indep"] or r["metrics"]).get("win"))
        n = len(valid)
        lo, hi = wilson(wins, n)
        turns = [(r["_indep"] or r["metrics"]).get("turns", 0) for r in valid]
        wasted = [r["metrics"].get("wasted", 0) for r in valid]
        inval = [r["metrics"].get("invalid_choices", 0) for r in valid]
        early = sum(1 for r in valid if not r["metrics"].get("finished"))
        avg = lambda xs: sum(xs) / len(xs) if xs else 0
        out.append(f"| {arm} | {n}/{len(rs)} | {wins}/{n} = {wins / n if n else 0:.0%} | {lo:.0%}–{hi:.0%} | "
                   f"{avg(turns):.1f} | {avg(wasted):.2f} | {avg(inval):.2f} | {early} | {mism} |")
        c = Counter()
        for r in valid:
            c.update(r["validity"]["policies_fired"])
        fired_all[arm] = c
        bad = [r for r in rs if not r["validity"]["valid"]]
        for r in bad:
            out.append(f"|  ↳ invalid | {Path(r['_file']).stem} | {r['validity']['problems']} | | | | | | |")
    # Margin metrics: lower-variance than win/loss.
    def vals(arm, f):
        return [f(r) for r in rows if r["spec"]["arm"] == arm and r["validity"]["valid"]]
    metrics = {
        "your Pokémon left at the end (0–6)": lambda r: 6 - r["metrics"].get("own_fainted", 6),
        "opponent Pokémon KO'd (0–6)": lambda r: r["metrics"].get("opp_fainted", 0),
        "your team HP left (0–1)": lambda r: r["metrics"].get("own_hp_left", 0),
        "wasted moves": lambda r: r["metrics"].get("wasted", 0),
    }
    a_, b_ = vals("baseline", lambda r: 0), vals("policy", lambda r: 0)
    if a_ and b_:
        out += ["", "| margin metric | baseline mean | policy mean | diff (policy−baseline) | 95% bootstrap CI |", "|---|---|---|---|---|"]
        for name, f in metrics.items():
            a, b = vals("baseline", f), vals("policy", f)
            lo, hi = boot_diff(a, b)
            out.append(f"| {name} | {sum(a)/len(a):.2f} | {sum(b)/len(b):.2f} | {sum(b)/len(b)-sum(a)/len(a):+.2f} | {lo:+.2f} … {hi:+.2f} |")
    for arm, c in fired_all.items():
        if c:
            out += ["", f"**Policy firings ({arm})**", ""] + [f"- `{k}`: {v}" for k, v in c.most_common()]
    return "\n".join(out)


if __name__ == "__main__":
    md = summarize(sys.argv[1] if len(sys.argv) > 1 else "dev")
    print(md)
    if "--md" in sys.argv:
        Path(sys.argv[sys.argv.index("--md") + 1]).write_text(md + "\n")
