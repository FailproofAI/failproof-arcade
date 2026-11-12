"""Plumbing test without an LLM: our seat answers every decision with a trivial rule.
python -m arcade.games.yugioh.selftest"""
import asyncio, json, random, sys, tempfile
from pathlib import Path
from arcade.core.env import EpisodeSpec
from arcade.games.yugioh.env import Env


async def main():
    d = Path(tempfile.mkdtemp(prefix="ygo-selftest-"))
    env = Env(EpisodeSpec("yugioh", "baseline", "selftest", 0, "dev"), d)
    await env.start()
    tools = {t.name: t for t in env.tools()}
    n = 0
    while not env.is_done() and n < 800:
        p = env.bridge.pending
        if p is None:
            await env._wait_decision(60)
            if env.bridge.pending is None:
                break
            continue
        req = p["req"]; ids = [o["id"] for o in req["options"]]
        if p["kind"] in ("select_card", "tribute"):
            pick = ids[: max(req["min"], 1)] if req["min"] > 0 else []
        elif p["kind"] == "idle":
            acts = [o for o in req["options"] if o["action"] in ("normal_summon", "go_to_battle_phase")]
            pick = [acts[0]["id"]] if acts and random.random() < 0.8 else [ids[-1]]
        elif p["kind"] == "battle":
            acts = [o for o in req["options"] if o["action"] == "attack"]
            pick = [acts[0]["id"]] if acts else [ids[-1]]
        else:
            pick = [ids[-1]]
        if n == 0:
            print(env.view()[:1500])
        await tools["choose"].handler({"option_ids": pick})
        n += 1
    print("decisions", n, json.dumps(env.metrics()))
    print("artifacts", env.artifacts())
    await env.close()

asyncio.run(main())
