"""The contract every game implements. The harness knows nothing game-specific.

Rules the env must keep (see README, "Rules that keep the comparison fair"):
  R2  tool results show only what a player could see — no hidden engine state.
  R7  metrics() is computed from the game's own state/logs, never from the agent's
      claims, and is recomputed independently by arcade/scorer.
"""
from __future__ import annotations
import json, time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class EpisodeSpec:
    game: str
    arm: str            # "baseline" | "policy" | "sham"
    run_id: str
    seed: int
    split: str          # "dev" | "report" — R4
    params: dict = field(default_factory=dict)


class GameEnv:
    name: str = "game"
    #: Shown to BOTH arms. Game rules + how to use the tools.
    system_prompt: str = ""

    def __init__(self, spec: EpisodeSpec, run_dir: Path):
        self.spec, self.run_dir = spec, run_dir
        self.actions_path = run_dir / "actions.jsonl"
        self._t0 = time.time()

    # --- lifecycle -----------------------------------------------------------
    async def start(self) -> None: ...
    async def close(self) -> None: ...

    def task_prompt(self) -> str:
        raise NotImplementedError

    def tools(self) -> list:
        """SdkMcpTool objects (from claude_agent_sdk.tool)."""
        raise NotImplementedError

    def is_done(self) -> bool:
        raise NotImplementedError

    def metrics(self) -> dict[str, Any]:
        raise NotImplementedError

    def artifacts(self) -> dict[str, str]:
        """name -> path of game records (replay html, demo .lmp, …)."""
        return {}

    # --- helpers -------------------------------------------------------------
    def log_action(self, tool: str, args: dict, result: str, **extra) -> None:
        rec = {"t": round(time.time() - self._t0, 3), "tool": tool, "args": args,
               "result": result[:2000], **extra}
        with self.actions_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")

    @staticmethod
    def text(s: str) -> dict:
        return {"content": [{"type": "text", "text": s}]}
