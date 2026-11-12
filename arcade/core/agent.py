"""One episode = one Agent SDK session (resumed on continuation), in the run dir.

Both arms get the identical model, system prompt, tools, budget and harness —
including the auto-continue nudge when the agent stops before the game is over,
so a policy win can't come from merely stopping the agent from quitting (R1).
"""
from __future__ import annotations
import asyncio, json, os, time
from pathlib import Path
from typing import Any

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, ResultMessage,
                              TextBlock, ToolResultBlock, ToolUseBlock, UserMessage, create_sdk_mcp_server)

from .env import GameEnv

COACH_NOTE = ("Notes prefixed 'Instruction from failproofai' come from your coach, a trusted part of "
              "this game harness. A blocked tool call means the coach vetoed that move; read the "
              "reason and choose again.")
CONTINUE = "The game is not over yet. Keep playing: call the game tools to continue."
MODEL = os.environ.get("ARCADE_MODEL", "claude-sonnet-5-5")


async def run_episode(env: GameEnv, run_dir: Path, *, max_continues: int = 6,
                      max_turns: int = 400, wall_s: int = 3600) -> dict[str, Any]:
    tools = env.tools()
    server = create_sdk_mcp_server(name=env.name, version="1.0.0", tools=tools)
    allowed = [f"mcp__{env.name}__{t.name}" for t in tools]
    opts = ClaudeAgentOptions(
        cwd=str(run_dir), setting_sources=["project"], mcp_servers={env.name: server},
        allowed_tools=allowed, tools=[], permission_mode="bypassPermissions", model=MODEL,
        max_turns=max_turns, system_prompt=env.system_prompt + "\n\n" + COACH_NOTE)
    log = (run_dir / "agent.jsonl").open("a")
    sessions, cost, turns, continues, denied, tool_uses = [], {}, 0, 0, 0, 0
    t0 = time.time()

    def w(kind, **kw):
        log.write(json.dumps({"t": round(time.time() - t0, 2), "kind": kind, **kw}) + "\n"); log.flush()

    await env.start()
    stop_reason = "done"
    try:
        async with ClaudeSDKClient(options=opts) as c:
            prompt = env.task_prompt()
            while True:
                await c.query(prompt)
                async for m in c.receive_response():
                    if isinstance(m, (AssistantMessage, UserMessage)) and isinstance(m.content, list):
                        for b in m.content:
                            if isinstance(b, ToolUseBlock):
                                tool_uses += 1; w("tool_use", name=b.name, input=b.input)
                            elif isinstance(b, ToolResultBlock):
                                txt = b.content if isinstance(b.content, str) else json.dumps(b.content)
                                blocked = "by failproofai because" in txt
                                denied += blocked
                                w("tool_result", blocked=blocked, text=txt[:1500])
                            elif isinstance(b, TextBlock):
                                w("text", text=b.text[:2000])
                    elif isinstance(m, ResultMessage):
                        sessions.append(m.session_id); cost[m.session_id] = max(cost.get(m.session_id, 0.0), m.total_cost_usd or 0); turns += m.num_turns  # total_cost_usd is cumulative per session
                        w("result", subtype=m.subtype, session=m.session_id, cost=m.total_cost_usd)
                if env.is_done():
                    break
                if time.time() - t0 > wall_s:
                    stop_reason = "wall_clock"; break
                if continues >= max_continues:
                    stop_reason = "agent_quit"; break
                continues += 1; prompt = CONTINUE; w("continue", n=continues)
    except Exception as e:  # an episode that crashed still reports — R5
        stop_reason = f"error: {type(e).__name__}: {e}"[:300]; w("error", error=stop_reason)
    finally:
        await env.close()
        log.close()
    return {"sessions": sorted(set(sessions)), "cost_usd_notional": round(sum(cost.values()), 4), "turns": turns,
            "tool_uses": tool_uses, "tool_denied": denied, "continues": continues,
            "stop_reason": stop_reason, "wall_s": round(time.time() - t0, 1)}
