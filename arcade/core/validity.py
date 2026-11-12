"""V1/V3/V4: a run only counts if enforcement was demonstrably present (policy arm)
or demonstrably absent (baseline), and the daemon never failed closed."""
from __future__ import annotations
import json, os
from pathlib import Path

ACTIVITY = Path(os.environ.get("HOME", "~")).expanduser() / ".failproofai" / "hook-activity"


def hook_events(session_id: str) -> list[dict]:
    out = []
    for f in sorted(ACTIVITY.glob("*.jsonl")):
        for line in f.read_text(errors="replace").splitlines():
            if session_id in line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def check(arm: str, session_ids: list[str]) -> dict:
    evs = [e for s in session_ids for e in hook_events(s)]
    decisions = {}
    for e in evs:
        decisions[e.get("decision")] = decisions.get(e.get("decision"), 0) + 1
    fired = {}
    for e in evs:  # a policy "fired" only when it changed something (deny/instruct)
        if e.get("decision") in (None, "allow"):
            continue
        key = f'{e.get("policyName")}:{e.get("decision")}'
        fired[key] = fired.get(key, 0) + 1
    unreachable = sum(1 for e in evs if "daemon-unreachable" in json.dumps(e))
    errors = sum(1 for e in evs if e.get("error") or e.get("policyError"))
    problems = []
    if arm in ("policy", "sham") and not evs:
        problems.append("policy arm recorded ZERO hook events")
    if arm == "baseline" and evs:
        problems.append(f"baseline arm recorded {len(evs)} hook events")
    if unreachable:
        problems.append(f"{unreachable} daemon-unreachable denies")
    return {"valid": not problems, "problems": problems, "hook_events": len(evs),
            "decisions": decisions, "policies_fired": fired, "policy_errors": errors}
