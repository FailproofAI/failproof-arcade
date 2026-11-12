"""Run the independent scorer over every DOOM result (inside the arcade-doom image,
which has the WAD): writes analysis/doom/scores/<run_id>.json."""
import json, glob
from pathlib import Path
from arcade.scorer.doom_score import score
out = Path("/arcade/repo/analysis/doom/scores"); out.mkdir(parents=True, exist_ok=True)
n = 0
for f in glob.glob("/arcade/repo/results/doom/**/*.json", recursive=True):
    r = json.load(open(f)); rid = r["spec"]["run_id"]
    if (out / f"{rid}.json").exists(): continue
    try:
        (out / f"{rid}.json").write_text(json.dumps(score(Path(r["run_dir"]), r["spec"]["params"].get("map", "E1M1")))); n += 1
    except Exception as e:
        print("skip", rid, e)
print("scored", n)
