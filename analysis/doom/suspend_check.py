"""Void episodes that were disturbed (host suspend, dropped API call, crash).

A run is voided — moved to results/doom/void/disturbed/ — when ANY of:
  * stop_reason is an infrastructure failure (error, wall_clock) — NOT agent_quit,
    which is a real outcome and is scored;
  * two consecutive game actions are > 120 s apart (an action normally takes
    < 20 s; a gap this long means the box was frozen or the API hung);
  * the run is invalid per the validity checks.
Voided runs are re-run by resume_report.sh, never scored.
    python analysis/doom/suspend_check.py [split]   (default: report)
"""
import json, shutil, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
split = sys.argv[1] if len(sys.argv) > 1 else "report"
void = REPO / "results/doom/void/disturbed"; void.mkdir(parents=True, exist_ok=True)
n = 0
for rf in sorted((REPO / "results/doom" / split).glob("*/*.json")):
    r = json.loads(rf.read_text()); why = []
    # agent_quit (the agent stopped and ignored the continue nudges) is a REAL outcome
    # and is scored; only infrastructure failures void a run.
    sr = r["episode"]["stop_reason"]
    if sr.startswith("error") or sr == "wall_clock": why.append(f"stop_reason={sr[:60]}")
    if not r["validity"]["valid"]: why.append(f"invalid={r['validity']['problems']}")
    acts = Path(r["run_dir"].replace("/arcade/repo", str(REPO))) / "actions.jsonl"
    ts = [json.loads(l).get("ts") for l in acts.read_text().splitlines() if l.strip()] if acts.exists() else []
    ts = [t for t in ts if t]
    gap = max((b - a for a, b in zip(ts, ts[1:])), default=0) / 1000
    if gap > 120: why.append(f"max_action_gap={gap:.0f}s")
    if why:
        n += 1; dest = void / rf.parent.name; dest.mkdir(exist_ok=True)
        shutil.move(str(rf), dest / rf.name); print("VOID", rf.name, "; ".join(why))
print(f"{n} run(s) voided")
