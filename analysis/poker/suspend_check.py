"""suspend_check.py <split> [--apply] — void sessions disturbed by a host suspend or infra errors.
Disturbed = any gap >120 s between consecutive agent/action log events, an error/wall_clock stop, invalid
validity, or a session that did not reach its end (hand cap or bust). Voided files move to results/poker/void/<split>/.
"""
import glob, json, os, shutil, sys
split = sys.argv[1]; apply = "--apply" in sys.argv
bad = []
for f in sorted(glob.glob(f"results/poker/{split}/*/*.json")):
    d = json.load(open(f)); run = d["run_dir"].replace("/arcade/repo/", "")
    why = []
    for log in ("agent.jsonl", "actions.jsonl"):
        ts = []
        try:
            ts = [json.loads(l).get("t") for l in open(os.path.join(run, log))]
        except FileNotFoundError:
            why.append(f"missing {log}")
        ts = [t for t in ts if isinstance(t, (int, float))]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        if gaps and max(gaps) > 120:
            why.append(f"{log} gap {max(gaps):.0f}s")
    if d["episode"].get("stop_reason") in ("error", "wall_clock"):
        why.append(f"stop {d['episode']['stop_reason']}")
    if not d.get("validity", {}).get("valid", True):
        why.append("invalid")
    if d["metrics"].get("done_reason") not in ("hand_cap", "bust"):
        why.append(f"done_reason {d['metrics'].get('done_reason')}")
    if why:
        bad.append((f, why))
for f, why in bad:
    print(os.path.basename(f), "; ".join(why))
    if apply:
        dst = f"results/poker/void/{split}/" + f.split("/")[-2]
        os.makedirs(dst, exist_ok=True)
        shutil.move(f, os.path.join(dst, os.path.basename(f)))
print(f"{len(bad)} disturbed sessions" + (" voided" if apply else " (dry run)"))
