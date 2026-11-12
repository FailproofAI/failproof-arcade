"""analysis/unciv/void_check.py <split> [--apply] — void games disturbed by infrastructure: a gap >120 s between
consecutive agent events (host suspend), an engine failure, or a non-'done' stop. Voided results move to
results/unciv/void/<split>-disturbed/<arm>/ (kept, never deleted). Prints the seeds still missing per arm."""
import json, glob, os, shutil, sys
split = sys.argv[1]; apply = "--apply" in sys.argv
SEEDS = range(1000, 1100) if split == "report" else None
void = {"baseline": [], "policy": []}; have = {"baseline": set(), "policy": set()}
for f in glob.glob(f"results/unciv/{split}/*/*.json"):
    d = json.load(open(f)); arm = d["spec"]["arm"]; rd = "runs/" + d["run_dir"].split("/runs/")[1]
    ts = [json.loads(l)["t"] for l in open(f"{rd}/agent.jsonl")]
    gap = max((b - a for a, b in zip(ts, ts[1:])), default=0)
    why = []
    if gap > 120: why.append(f"gap {gap:.0f}s")
    if d["metrics"].get("engine_broken"): why.append("engine " + str(d["metrics"]["engine_broken"])[:40])
    if d["episode"]["stop_reason"] != "done": why.append("stop " + d["episode"]["stop_reason"])
    if not d["validity"]["valid"]: why.append("invalid")
    if why:
        void[arm].append((d["spec"]["seed"], why))
        if apply:
            dst = f"results/unciv/void/{split}-disturbed/{arm}"; os.makedirs(dst, exist_ok=True); shutil.move(f, dst)
    else:
        have[arm].add(d["spec"]["seed"])
for arm in void:
    print(arm, "void:", sorted(void[arm]))
    if SEEDS: print(arm, "missing:", " ".join(str(s) for s in SEEDS if s not in have[arm]))
