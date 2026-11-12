// V2: compare calc predictions for OUR attacks against the damage the server reported.
// node calc_audit.mjs <run_dir>...   → per-hit: predicted [min,max] % of opp current HP vs actual.
import { readFileSync } from "node:fs";
import * as K from "../lib/pokemon/calc.mjs";
import { norm } from "../lib/pokemon/know.mjs";
let n = 0, inside = 0, below = 0, above = 0; const bad = [];
for (const dir of process.argv.slice(2)) {
  const S = readFileSync(dir + "/visible_states.jsonl", "utf8").trim().split("\n").map((l) => JSON.parse(l));
  for (let i = 0; i + 1 < S.length; i++) {
    const st = S[i], nx = S[i + 1];
    if (!st.your_decision_needed || !st.your_active || !st.opponent_active) continue;
    const log = nx.log_since_last_decision ?? [];
    const meName = norm(st.your_active.species), opName = norm(st.opponent_active.species);
    for (let j = 0; j < log.length; j++) {
      const p = log[j].split("|");
      if (p[0] !== "move") continue;
      const user = norm(p[1].split(": ")[1] ?? ""), target = norm((p[3] ?? "").split(": ")[1] ?? "");
      if (!meName.startsWith(user.slice(0, 5)) || !opName.startsWith(target.slice(0, 5))) continue;
      if (log.slice(j, j + 4).some((l) => /^-crit|^-miss|\[miss\]/.test(l))) continue;
      const dmg = log.slice(j + 1, j + 4).find((l) => l.startsWith("-damage|") && norm(l.split("|")[1].split(": ")[1] ?? "").startsWith(target.slice(0, 5)));
      if (!dmg || dmg.includes("[from]")) continue;
      const after = Number(dmg.split("|")[2].split("/")[0]) / 100;
      const before = Number(String(st.opponent_active.hp).replace("%", "")) / 100;
      if (!(before > 0)) continue;
      const actual = (before - after) / before;
      const h = K.hit(K.mon(st.your_active, true), K.mon(st.opponent_active, false), norm(p[2]), K.field(st, true));
      if (!h || h.max === 0) continue;
      if (after === 0) { if (h.max >= actual - 0.02) { n++; inside++; } continue; } // KO: only check it was predictable
      n++;
      if (actual < h.min - 0.03) { below++; bad.push(`${p[2]} on ${opName}: pred ${K.pct(h.min)}–${K.pct(h.max)} actual ${K.pct(actual)}`); }
      else if (actual > h.max + 0.03) { above++; bad.push(`${p[2]} on ${opName}: pred ${K.pct(h.min)}–${K.pct(h.max)} actual ${K.pct(actual)}`); }
      else inside++;
    }
  }
}
console.log(JSON.stringify({ hits: n, inside, actualBelowPred: below, actualAbovePred: above }));
console.log(bad.slice(0, 25).join("\n"));
