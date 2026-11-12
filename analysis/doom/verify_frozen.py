"""R6 check: every policy run in a report split installed exactly the frozen pack.
    python analysis/doom/verify_frozen.py <split> <frozen-file> <pack-dir>"""
import hashlib, json, glob, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
split, ff, pack = (sys.argv[1:4] + [None] * 3)[:3] if len(sys.argv) > 1 else ("report-v3", "analysis/doom/frozen.txt", "doom")
frozen = {l.split()[1]: l.split()[0] for l in (REPO / ff).read_text().splitlines() if l and not l.startswith("#")}
want = {"doom-policies.mjs": frozen[f"policies/{pack}/doom-policies.mjs"],
        "lib/doom/obs.mjs": frozen.get(f"policies/{pack}/lib/doom/obs.mjs") or frozen["policies/lib/doom/obs.mjs"]}
ok = bad = 0
for rf in glob.glob(str(REPO / f"results/doom/{split}/policy/*.json")):
    run = Path(json.loads(Path(rf).read_text())["run_dir"].replace("/arcade/repo", str(REPO)))
    got = {k: hashlib.sha256((run / ".failproofai/policies" / k).read_bytes()).hexdigest() for k in want}
    if got == want: ok += 1
    else: bad += 1; print("MISMATCH", run.name)
print(f"frozen-pack check ({split}): {ok} match, {bad} mismatch")
