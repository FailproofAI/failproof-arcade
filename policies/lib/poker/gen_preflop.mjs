// Generates preflop.json: equity vs a random hand for all 169 starting-hand classes, and the
// percentile of each class (share of the 1326 combos that are at least as strong). Deterministic.
import { equity, RANKS } from "./equity.mjs";
import { writeFileSync } from "node:fs";
const rows = [];
for (let hi = 12; hi >= 0; hi--) for (let lo = hi; lo >= 0; lo--) {
  const kinds = hi === lo ? ["pair"] : ["s", "o"];
  for (const k of kinds) {
    const a = hi, b = k === "s" ? lo : lo + 13;            // diamonds, then hearts for offsuit
    const name = hi === lo ? RANKS[hi] + RANKS[lo] : RANKS[hi] + RANKS[lo] + k;
    const hole = hi === lo ? [hi, hi + 13] : [a, b];
    const combos = hi === lo ? 6 : k === "s" ? 4 : 12;
    rows.push({ name, eq: equity(hole, [], { n: 6000, seed: 1234 + rows.length }), combos });
  }
}
rows.sort((x, y) => y.eq - x.eq);
let acc = 0;
const out = {};
for (const r of rows) { acc += r.combos; out[r.name] = { eq: +r.eq.toFixed(4), top: +(acc / 1326).toFixed(4) }; }
writeFileSync(new URL("./preflop.json", import.meta.url), JSON.stringify(out));
console.log(rows.length, rows.slice(0, 3), rows.slice(-2));
