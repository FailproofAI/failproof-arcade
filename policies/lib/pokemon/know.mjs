// Public Pokémon knowledge (from the pinned Showdown data), plus readers for the
// state the agent was shown. Nothing here touches the live engine (R2).
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const load = (f) => JSON.parse(readFileSync(join(here, f), "utf8"));
export const CHART = load("typechart.json");   // CHART[defType][atkType] = 0 normal | 1 weak | 2 resist | 3 immune
export const DEX = load("pokedex.json");
export const MOVES = load("moves.json");
export const SETS = load("randbats-sets.json");

export const norm = (s) => String(s ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");

export function mult(atkType, defTypes) {
  let m = 1;
  for (const t of defTypes) {
    const v = CHART[t]?.[atkType];
    if (v === 1) m *= 2; else if (v === 2) m *= 0.5; else if (v === 3) m *= 0;
  }
  return m;
}

// Abilities that make a target immune to a move type.
const ABILITY_IMMUNE = { levitate: "ground", eartheater: "ground", flashfire: "fire", wellbakedbody: "fire",
  waterabsorb: "water", stormdrain: "water", dryskin: "water", voltabsorb: "electric", lightningrod: "electric",
  motordrive: "electric", sapsipper: "grass" };

export function defenderTypes(opp) {
  if (opp?.terastallized && typeof opp.terastallized === "string") return [opp.terastallized];
  return opp?.types ?? DEX[norm(opp?.species)]?.types ?? [];
}

export function possibleAbilities(opp) {
  if (opp?.ability) return [norm(opp.ability)];
  const sp = norm(opp?.species);
  return SETS[sp]?.abilities ?? DEX[sp]?.abilities ?? [];
}

/** Is `moveId` certainly/possibly unable to affect `opp`? */
export function immunity(moveId, opp) {
  const mv = MOVES[norm(moveId)];
  if (!mv || !opp) return { certain: false, possible: false };
  const out = { certain: false, possible: false, why: null };
  if (mv.cat !== "status" || mv.status === "par" && mv.type === "electric") {
    if (!mv.ignoreImmunity && mult(mv.type, defenderTypes(opp)) === 0) {
      return { certain: true, possible: true, why: `${opp.species} (${defenderTypes(opp).join("/")}) is immune to ${mv.type}-type moves` };
    }
  }
  const abil = possibleAbilities(opp);
  const hits = abil.filter((a) => ABILITY_IMMUNE[a] === mv.type);
  if (hits.length && mv.target !== "self" && mv.cat !== "status") {
    out.possible = true;
    out.certain = hits.length === abil.length;
    out.why = `${opp.species} ${out.certain ? "has" : "may have"} ${hits.join("/")}, which blocks ${mv.type}-type moves`;
  }
  return out;
}

/** The last state the agent was shown, or null. */
export function visible(ctx) {
  try { return JSON.parse(readFileSync(join(ctx.session?.cwd ?? "", "visible_state.json"), "utf8")); }
  catch { return null; }
}

// Random-battle sets use 85 EVs / 31 IVs / neutral nature in every stat.
const STAGE = (b) => (b >= 0 ? (2 + b) / 2 : 2 / (2 - b));
export function estSpeed(mon, sideConds = []) {
  const base = DEX[norm(mon?.species)]?.base?.spe;
  const lvl = mon?.level ?? 100;
  let s = mon?.stats?.spe ?? (base != null ? Math.floor(((2 * base + 31 + 21) * lvl) / 100) + 5 : null);
  if (s == null) return null;
  s *= STAGE(mon?.boosts?.spe ?? 0);
  if (mon?.status === "PAR") s *= 0.5;
  if (norm(mon?.item) === "choicescarf") s *= 1.5;
  if (sideConds.map(norm).includes("tailwind")) s *= 2;
  return Math.floor(s);
}
