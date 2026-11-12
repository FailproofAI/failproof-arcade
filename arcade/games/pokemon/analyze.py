"""Failure taxonomy for Pokémon runs (python -m arcade.games.pokemon.analyze <split> [arm]).

Pairs every committed decision with the state the agent saw just before it, then
classifies it with public game data (the same data policies use).
"""
from __future__ import annotations
import csv, glob, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LIB = REPO / "policies" / "lib" / "pokemon"
CHART = json.loads((LIB / "typechart.json").read_text())
MOVES = json.loads((LIB / "moves.json").read_text())
DEX = json.loads((LIB / "pokedex.json").read_text())
SETS = json.loads((LIB / "randbats-sets.json").read_text())
ABIL_IMM = {"levitate": "ground", "eartheater": "ground", "flashfire": "fire", "wellbakedbody": "fire",
            "waterabsorb": "water", "stormdrain": "water", "dryskin": "water", "voltabsorb": "electric",
            "lightningrod": "electric", "motordrive": "electric", "sapsipper": "grass"}
STATUS_MOVES = {"thunderwave", "willowisp", "toxic", "spore", "sleeppowder", "hypnosis", "yawn", "glare",
                "stunspore", "poisonpowder", "nuzzle_x", "lovelykiss", "sing", "darkvoid", "toxicthread"}
norm = lambda s: re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def mult(t, defs):
    m = 1.0
    for d in defs:
        v = CHART.get(d, {}).get(t, 0)
        m *= {0: 1, 1: 2, 2: 0.5, 3: 0}[v]
    return m


def dtypes(opp):
    t = opp.get("terastallized")
    return [t] if isinstance(t, str) else opp.get("types") or DEX.get(norm(opp.get("species")), {}).get("types", [])


def abilities(opp):
    if opp.get("ability"):
        return [norm(opp["ability"])]
    sp = norm(opp.get("species"))
    return SETS.get(sp, {}).get("abilities") or DEX.get(sp, {}).get("abilities", [])


def classify(st: dict, tool: str, args: dict) -> list[str]:
    out = []
    opp, me = st.get("opponent_active") or {}, st.get("your_active") or {}
    avail = st.get("available_moves") or []
    if tool.endswith("use_move"):
        mid = norm(args.get("move"))
        mv = MOVES.get(mid)
        if not mv or not opp:
            return out
        defs = dtypes(opp)
        dmg = mv["cat"] != "status" and (mv["bp"] or 0) > 0
        eff = mult(mv["type"], defs)
        ab = abilities(opp)
        if mv["cat"] != "status" and not mv.get("ignoreImmunity") and eff == 0:
            out.append("move_into_type_immunity")
        elif dmg and ab and all(ABIL_IMM.get(a) == mv["type"] for a in ab):
            out.append("move_into_ability_immunity")
        if mid in STATUS_MOVES or (mv["cat"] == "status" and mv.get("status")):
            if opp.get("status"):
                out.append("status_into_already_statused")
            elif mv.get("status") == "par" and mv["type"] == "electric" and ("ground" in defs or "electric" in defs):
                out.append("status_into_type_immunity")
            elif mv.get("status") in ("psn", "tox") and ("steel" in defs or "poison" in defs):
                out.append("status_into_type_immunity")
            elif mv.get("status") == "brn" and "fire" in defs:
                out.append("status_into_type_immunity")
        if dmg and 0 < eff <= 0.5:
            better = [m for m in avail if (m.get("base_power") or 0) >= 60 and m["category"] != "status"
                      and mult(m["type"], defs) >= 1]
            if better:
                out.append("resisted_move_with_neutral_or_better_option")
        if dmg and eff < 2:
            se = [m for m in avail if (m.get("base_power") or 0) >= 60 and m["category"] != "status"
                  and mult(m["type"], defs) >= 2 and norm(m["id"]) != mid]
            if se:
                out.append("missed_super_effective_option")
        if mid == "leechseed" and "grass" in defs:
            out.append("status_into_type_immunity")
        if mid in ("rest",) and me.get("hp", "").split("/")[0] == me.get("hp", "/").split("/")[-1]:
            out.append("rest_at_full_hp")
        if mid == "sleeptalk" and me.get("status") != "SLP":
            out.append("sleeptalk_while_awake")
        if mv.get("sideCondition") and norm(mv["sideCondition"]) in [norm(x) for x in st.get("opponent_side", [])]:
            out.append("hazard_already_up")
    elif tool.endswith("switch"):
        tgt = next((p for p in st.get("your_team", []) if norm(p["species"]) == norm(args.get("pokemon"))), None)
        if tgt and opp:
            for rm in opp.get("revealed_moves", []):
                m = MOVES.get(norm(rm))
                if m and m["cat"] != "status" and mult(m["type"], tgt["types"]) >= 2 and not st.get("must_switch"):
                    out.append("switch_into_revealed_super_effective"); break
    return out


def decisions(run: Path):
    states = [json.loads(l) for l in (run / "visible_states.jsonl").read_text().splitlines()] if (run / "visible_states.jsonl").exists() else []
    agent = [json.loads(l) for l in (run / "agent.jsonl").read_text().splitlines()]
    uses = [a for a in agent if a["kind"] == "tool_use"]
    results = [a for a in agent if a["kind"] == "tool_result"]
    si, cur = 1, states[0] if states else {}
    for u, r in zip(uses, results):
        if r.get("blocked"):
            yield cur, u, True
            continue
        if si < len(states):
            before, cur = cur, states[si]; si += 1
            if not (cur.get("note") or "").startswith("INVALID"):
                yield before, u, False


def main(split: str, arm: str = "baseline"):
    counts, examples, per_run, outcomes = Counter(), defaultdict(list), {}, {}
    for f in sorted(glob.glob(str(REPO / "results" / "pokemon" / split / arm / "*.json"))):
        res = json.loads(Path(f).read_text())
        run = Path(res["run_dir"].replace("/arcade/repo", str(REPO)))
        rid = res["spec"]["run_id"]
        c = Counter()
        for st, u, blocked in decisions(run):
            if blocked:
                continue
            for k in classify(st, u["name"], u["input"]):
                c[k] += 1
                if len(examples[k]) < 4 and rid not in examples[k]:
                    examples[k].append(rid)
        counts.update(c); per_run[rid] = c
        outcomes[rid] = res["metrics"]
    if res := outcomes:
        n = len(res)
        print(f"{arm}/{split}: {n} runs, wins {sum(m.get('win', False) for m in res.values())}")
    for k, v in counts.most_common():
        print(f"{k:48s} {v:4d}  in {sum(1 for c in per_run.values() if c[k])} runs")
    out = REPO / "analysis" / "pokemon" / f"failures-{split}-{arm}.csv"
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["failure_type", "count", "runs_with_it", "example_run_ids"])
        for k, v in counts.most_common():
            w.writerow([k, v, sum(1 for c in per_run.values() if c[k]), " ".join(examples[k])])
    print("wrote", out)


if __name__ == "__main__":
    main(*sys.argv[1:])
