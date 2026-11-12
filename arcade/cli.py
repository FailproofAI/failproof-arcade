"""python -m arcade.cli run --game pokemon --arm baseline --n 5 --split dev"""
from __future__ import annotations
import argparse, asyncio, importlib, json, os, time, uuid
from pathlib import Path

from .core import rundir, validity
from .core.agent import run_episode, MODEL
from .core.env import EpisodeSpec

REPO = Path(__file__).resolve().parents[1]
RUNS = Path(os.environ.get("ARCADE_RUNS", "/tmp/arcade-runs"))
RESULTS = Path(os.environ.get("ARCADE_RESULTS", REPO / "results"))


def emit_cloud(spec: EpisodeSpec, res: dict) -> None:
    """Optional: with FAILPROOFAI_CLOUD_TOKEN set, the score also lands in FailproofAI Cloud on its session."""
    if not os.environ.get("FAILPROOFAI_CLOUD_TOKEN"):
        return
    try:
        from failproofai_sdk import event
        for sid in res["episode"]["sessions"][:1]:
            m = {f"fw_{k}": v for k, v in res["metrics"].items() if isinstance(v, (int, float, str, bool))}
            event.agent_end(session_id=sid, agent_id=f"claude-{spec.run_id}", outcome=res["episode"]["stop_reason"],
                            summary=f"{spec.game}/{spec.arm} {spec.run_id}", fw_game=spec.game, fw_arm=spec.arm,
                            fw_split=spec.split, fw_valid=res["validity"]["valid"], **m)
    except Exception as e:
        print("cloud emit failed:", e)


async def one(game: str, arm: str, i: int, split: str, seed: int, params: dict) -> dict:
    run_id = f"{game}-{arm}-{split}-{time.strftime('%m%d%H%M%S')}-{i:03d}-{uuid.uuid4().hex[:4]}"
    run_dir = rundir.prepare(RUNS, game, arm, run_id, params.get("pack"))  # pack: policies/<pack>/ (default: policies/<game>/)
    spec = EpisodeSpec(game=game, arm=arm, run_id=run_id, seed=seed, split=split, params=params)
    mod = importlib.import_module(f"arcade.games.{game}.env")
    env = mod.Env(spec, run_dir)
    ep = await run_episode(env, run_dir, **mod.EPISODE_LIMITS)
    await asyncio.sleep(2)  # let the last hook lines land
    res = {"spec": spec.__dict__, "model": MODEL, "episode": ep, "metrics": env.metrics(),
           "validity": validity.check(arm, ep["sessions"]), "artifacts": env.artifacts(),
           "run_dir": str(run_dir)}
    out = RESULTS / game / split / arm
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{run_id}.json").write_text(json.dumps(res, indent=2, default=str))
    emit_cloud(spec, res)
    v = res["validity"]
    print(f"[{run_id}] {json.dumps(res['metrics'])} | {ep['stop_reason']} | hooks={v['hook_events']} "
          f"fired={v['policies_fired']} valid={v['valid']} {v['problems']}", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--game", required=True); r.add_argument("--arm", required=True)
    r.add_argument("--n", type=int, default=1); r.add_argument("--split", default="dev")
    r.add_argument("--seed", type=int, default=0); r.add_argument("--param", action="append", default=[])
    r.add_argument("--parallel", type=int, default=1)
    a = ap.parse_args()
    params = dict(p.split("=", 1) for p in a.param)

    async def go():
        sem = asyncio.Semaphore(a.parallel)
        async def g(i):
            async with sem:
                return await one(a.game, a.arm, i, a.split, a.seed + i, params)
        await asyncio.gather(*(g(i) for i in range(a.n)))
    asyncio.run(go())


if __name__ == "__main__":
    main()
