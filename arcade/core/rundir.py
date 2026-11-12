"""Builds the per-run project directory. Its basename labels the agent in Cloud
(agent_id = claude-<basename>), and its .claude/settings.json is the ONLY thing
that differs between arms (R1)."""
from __future__ import annotations
import json, shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOOK_EVENTS = ["PreToolUse", "PostToolUse", "Stop", "SessionStart", "SessionEnd", "UserPromptSubmit"]


def _settings() -> dict:
    hooks = {}
    for ev in HOOK_EVENTS:
        entry = {"hooks": [{"type": "command", "command": f"failproofai --hook {ev}", "timeout": 60}]}
        if ev.endswith("ToolUse"):
            entry["matcher"] = "*"
        hooks[ev] = [entry]
    return {"hooks": hooks}


def prepare(runs_root: Path, game: str, arm: str, run_id: str, pack: str | None = None) -> Path:
    d = runs_root / f"{game}-{arm}" / run_id
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    if arm in ("policy", "sham"):
        (d / ".claude").mkdir()
        (d / ".claude" / "settings.json").write_text(json.dumps(_settings(), indent=2))
        pol = d / ".failproofai" / "policies"
        pol.mkdir(parents=True)
        src = REPO / "policies" / (pack or (game if arm == "policy" else f"{game}-sham"))
        for f in src.glob("*policies.mjs"):
            shutil.copy(f, pol / f.name)
        # Game-knowledge libs, importable as ./lib/<x>.mjs from the policies. A pack
        # may carry its own lib/ (so a frozen pack keeps its exact helpers);
        # otherwise the shared policies/lib is used.
        lib = src / "lib" if (src / "lib").is_dir() else REPO / "policies" / "lib"
        if lib.exists():
            shutil.copytree(lib, pol / "lib")
        if not list(pol.glob("*policies.mjs")):
            raise RuntimeError(f"{arm} arm but no *policies.mjs in {src}")
        # No builtins: only our game policies run.
        (d / ".failproofai" / "policies-config.json").write_text(json.dumps({"enabledPolicies": []}))
    return d
