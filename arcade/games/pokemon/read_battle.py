"""Turn-by-turn reader: python -m arcade.games.pokemon.read_battle <run_dir> [--brief]"""
from __future__ import annotations
import json, sys
from pathlib import Path


def short(m):
    if not m:
        return "-"
    return f"{m['species']}({m.get('hp')}{',' + m['status'] if m.get('status') else ''}{',T:' + str(m['terastallized']) if m.get('terastallized') else ''})"


def main(run: str):
    run = Path(run)
    states = [json.loads(l) for l in (run / "visible_states.jsonl").read_text().splitlines()]
    agent = [json.loads(l) for l in (run / "agent.jsonl").read_text().splitlines()]
    si, cur = 1, states[0]
    pending_text = []
    print(f"T{cur['turn']} start: {short(cur.get('your_active'))} vs {short(cur.get('opponent_active'))}")
    uses = iter(a for a in agent)
    for a in agent:
        if a["kind"] == "text":
            pending_text.append(a["text"].replace("\n", " ")[:220])
        elif a["kind"] == "tool_use":
            last_use = a
        elif a["kind"] == "tool_result":
            name = last_use["name"].split("__")[-1]
            if a.get("blocked"):
                print(f"   VETO {name} {last_use['input']}: {a['text'].split('because: ')[-1][:200]}")
                continue
            if name == "battle_state":
                if si < len(states):
                    cur = states[si]; si += 1
                continue
            before = cur
            if si < len(states):
                cur = states[si]; si += 1
            why = (" | why: " + " / ".join(pending_text)) if pending_text else ""
            pending_text = []
            print(f"T{before.get('turn')} {short(before.get('your_active'))} vs {short(before.get('opponent_active'))} "
                  f"-> {name} {last_use['input'].get('move') or last_use['input'].get('pokemon')}"
                  f"{' +TERA' if last_use['input'].get('tera') else ''}{why}")
            ev = [l for l in cur.get("log_since_last_decision", []) if l.split('|')[0] in ("move", "faint", "-supereffective", "-resisted", "-immune", "-crit", "switch", "-terastallize", "win", "cant", "-fail", "-miss")]
            print("      " + "  ".join(e.replace("|p1a: ", " ").replace("|p2a: ", " ")[:70] for e in ev)[:600])
    if pending_text:
        print("END:", " / ".join(pending_text)[:500])


if __name__ == "__main__":
    main(sys.argv[1])
