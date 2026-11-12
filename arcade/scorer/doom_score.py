"""Independent DOOM scorer (R7/V5): recomputes metrics from the raw run logs.

Inputs: <run_dir>/actions.jsonl (what the game returned after each action) and
the WAD (exit lines). Does not trust the env's own counters except where the log
text IS the counter (HP, kills).
  progress_to_exit  = straight-line distance to the exit at the start minus the
                      closest the player got (map units; 0 = no progress).
  exit_closest      = that closest distance.
  shots/hits        = trigger pulls / hits reported by each shoot result.
"""
from __future__ import annotations
import json, re
from pathlib import Path

POS = re.compile(r"position \[(-?\d+), (-?\d+)\]")
FIRED = re.compile(r"fired (\d+) — (\d+) hit\(s\), (\d+) kill")


def score(run_dir: Path, map_name: str) -> dict:
    from arcade.scorer.doom_exits import dist_to_exit
    acts = [json.loads(l) for l in (run_dir / "actions.jsonl").read_text().splitlines() if l.strip()]
    pos = [tuple(map(int, m.groups())) for a in acts if (m := POS.search(a["result"]))]
    d = [dist_to_exit(map_name, x, y) for x, y in pos]
    shots = hits = 0
    for a in acts:
        if a["tool"] == "shoot" and (m := FIRED.search(a["result"])):
            shots += int(m.group(1)); hits += int(m.group(2))
    return {"exit_start": round(d[0]) if d else None, "exit_closest": round(min(d)) if d else None,
            "progress_to_exit": round(d[0] - min(d)) if d else None,
            "shots_pulled": shots, "hits_logged": hits,
            "accuracy_logged": round(hits / shots, 3) if shots else None}


if __name__ == "__main__":
    import sys
    print(json.dumps(score(Path(sys.argv[1]), sys.argv[2])))
