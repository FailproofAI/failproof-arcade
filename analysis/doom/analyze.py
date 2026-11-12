"""DOOM failure taxonomy + per-arm summary, from the raw run logs.

    python analysis/doom/analyze.py <split> [--csv analysis/doom/failures.csv]

Reads results/doom/<split>/<arm>/*.json and each run's actions.jsonl (what the
game returned) and agent.jsonl (what the agent asked for, incl. vetoed calls).
"""
from __future__ import annotations
import argparse, csv, json, re, statistics as st
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
VIS = re.compile(r"(ENEMY|item) (\w+) bearing ([+-]\d+)° dist (\d+)")
HP = re.compile(r"HP (-?\d+)")
POS = re.compile(r"position \[(-?\d+), (-?\d+)\]")


def parse_obs(txt: str) -> dict:
    vis = [{"kind": k, "thing": t, "bearing": int(b), "dist": int(d)} for k, t, b, d in VIS.findall(txt)]
    hp = HP.search(txt); pos = POS.search(txt)
    return {"vis": vis, "hp": int(hp.group(1)) if hp else None,
            "pos": (int(pos.group(1)), int(pos.group(2))) if pos else None, "blocked": "BLOCKED" in txt}


def failures_for_run(run_dir: Path) -> dict[str, int]:
    acts = [json.loads(l) for l in (run_dir / "actions.jsonl").read_text().splitlines() if l.strip()]
    f = defaultdict(int)
    prev = parse_obs(acts[0]["result"]) if acts else None   # first line = task-prompt look
    cells = set([(prev["pos"][0] // 128, prev["pos"][1] // 128)]) if prev and prev["pos"] else set()
    turn_streak = 0
    last_tool, last_args = None, None
    for a in acts[1:]:
        tool, args, obs = a["tool"], a["args"], parse_obs(a["result"])
        enemies = [v for v in prev["vis"] if v["kind"] == "ENEMY"]
        if tool == "shoot":
            if not enemies:
                f["shoot_no_enemy_visible"] += 1
            elif min(abs(e["bearing"]) for e in enemies) > 8:
                f["shoot_enemy_off_center"] += 1
            if "NO AMMO" in a["result"]:
                f["shoot_no_ammo"] += 1
        if tool in ("move", "strafe") and obs["blocked"]:
            f["move_blocked"] += 1
            if last_tool == tool and prev["blocked"] and last_args == args:
                f["repeat_blocked_move"] += 1
        if tool == "turn":
            turn_streak += 1
            if turn_streak == 4:
                f["spin_4plus_turns"] += 1
        elif tool != "look":
            turn_streak = 0
        if prev["hp"] is not None and prev["hp"] < 40 and any(v["thing"] in ("Medikit", "Stimpack") for v in prev["vis"]):
            f["low_hp_health_visible"] += 1
        if enemies and tool in ("move",) and min(e["dist"] for e in enemies) < 600 and "damage" in a["result"]:
            f["walked_into_fire"] += 1
        if tool in ("move", "strafe") and obs["pos"]:
            c = (obs["pos"][0] // 128, obs["pos"][1] // 128)
            if c in cells and not obs["blocked"]:
                f["move_to_visited_area"] += 1
            cells.add(c)
        if tool == "look":
            f["look_calls"] += 1
        last_tool, last_args, prev = tool, args, obs
    return dict(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split"); ap.add_argument("--csv")
    a = ap.parse_args()
    root = REPO / "results" / "doom" / a.split
    rows, fails = defaultdict(list), defaultdict(lambda: defaultdict(list))
    for arm_dir in sorted(root.glob("*")):
        for rf in sorted(arm_dir.glob("*.json")):
            r = json.loads(rf.read_text())
            r["_fail"] = failures_for_run(Path(r["run_dir"].replace("/arcade/repo", str(REPO))))
            rows[arm_dir.name].append(r)
            for k, n in r["_fail"].items():
                fails[arm_dir.name][k].append((n, r["spec"]["run_id"]))
    keys = ["exit_reached", "died", "kills", "items", "damage_taken", "shots", "hits", "wasted_shots",
            "cells_explored", "stuck_moves", "actions_used"]
    for arm, rs in rows.items():
        print(f"\n## {arm}  (n={len(rs)}, valid={sum(r['validity']['valid'] for r in rs)})")
        for k in keys:
            xs = [float(r["metrics"][k]) for r in rs if r["metrics"].get(k) is not None]
            if xs:
                print(f"  {k:16s} mean {st.mean(xs):7.2f}  sd {st.pstdev(xs):6.2f}  min {min(xs):5.0f} max {max(xs):5.0f}")
        acc = [r["metrics"]["hits"] / r["metrics"]["shots"] for r in rs if r["metrics"]["shots"]]
        if acc:
            print(f"  {'accuracy':16s} mean {st.mean(acc):7.2f}")
        print("  failures/run:", {k: round(sum(n for n, _ in v) / len(rs), 2) for k, v in sorted(fails[arm].items())})
    if a.csv:
        with open(a.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["arm", "failure_type", "total", "runs_with_it", "per_run_mean", "example_run_ids"])
            for arm, ft in fails.items():
                for k, v in sorted(ft.items(), key=lambda kv: -sum(n for n, _ in kv[1])):
                    tot = sum(n for n, _ in v)
                    w.writerow([arm, k, tot, len(v), round(tot / len(rows[arm]), 2),
                                " ".join(rid for _, rid in sorted(v, reverse=True)[:3])])
        print("wrote", a.csv)


if __name__ == "__main__":
    main()
