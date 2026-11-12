// Damage / KO facts from PUBLIC information only (R2), via @smogon/calc (pinned in the image).
//  - our side: what the agent sees (species, level, item, ability, boosts, status, HP, tera)
//  - opponent: visible species/level/HP%/status/boosts/tera + revealed item/ability; anything
//    unrevealed comes from the published random-battle sets (randbats-sets.json), never the engine.
// Random-battle sets use 85 EVs / 31 IVs / neutral nature.
import { createRequire } from "node:module";
import { SETS, MOVES, norm } from "./know.mjs";

let C = null;
try { C = createRequire("/opt/calc/")("@smogon/calc"); } catch { C = null; }
export const available = () => !!C;
const gen = C ? C.Generations.get(9) : null;
const EV = { hp: 85, atk: 85, def: 85, spa: 85, spd: 85, spe: 85 };
const STATUS = { BRN: "brn", PAR: "par", PSN: "psn", TOX: "tox", SLP: "slp", FRZ: "frz" };
const WEATHER = { sunnyday: "Sun", desolateland: "Harsh Sunshine", raindance: "Rain", primordialsea: "Heavy Rain", sandstorm: "Sand", snowscape: "Snow", snow: "Snow", hail: "Hail" };
const TERRAIN = { electricterrain: "Electric", grassyterrain: "Grassy", psychicterrain: "Psychic", mistyterrain: "Misty" };

const spName = (id) => gen?.species.get(norm(id))?.name;
const itemName = (id) => (id && id !== "unknown_item" ? gen?.items.get(norm(id))?.name : undefined);
const abilName = (id) => (id ? gen?.abilities.get(norm(id))?.name : undefined);
const moveName = (id) => gen?.moves.get(norm(id))?.name;
const boosts = (b) => { const o = {}; for (const [k, v] of Object.entries(b ?? {})) if (["atk", "def", "spa", "spd", "spe"].includes(k)) o[k] = v; return o; };

function hpFrac(hp) {
  const s = String(hp ?? "100%");
  if (s.includes("/")) { const [a, b] = s.split("/").map(Number); return b ? a / b : 1; }
  return Number(s.replace("%", "")) / 100;
}

export function mon(m, mine) {
  if (!C || !m) return null;
  const name = spName(m.species);
  if (!name) return null;
  const sets = SETS[norm(m.species)];
  const ability = abilName(m.ability) ?? abilName(sets?.abilities?.[0]);
  const tera = typeof m.terastallized === "string" ? m.terastallized : undefined;
  const p = new C.Pokemon(gen, name, {
    level: m.level ?? sets?.level ?? 80, evs: EV, nature: "Hardy",
    item: itemName(m.item), ability, boosts: boosts(m.boosts), status: STATUS[m.status] ?? "",
    teraType: tera ? tera[0].toUpperCase() + tera.slice(1) : undefined,
  });
  if (mine && m.stats) {
    for (const k of ["atk", "def", "spa", "spd", "spe"]) if (m.stats[k]) { p.rawStats[k] = m.stats[k]; p.stats[k] = m.stats[k]; }
    const s = String(m.hp ?? "");
    if (s.includes("/")) { const [a, b] = s.split("/").map(Number); if (b) { p.rawStats.hp = p.stats.hp = b; p.originalCurHP = p.curHP = Math.max(1, a); return p; } }
  }
  p.originalCurHP = p.curHP = Math.max(1, Math.round(p.maxHP() * hpFrac(m.hp)));
  return p;
}

export function field(st, attackerIsMe) {
  if (!C) return null;
  const w = (st.weather ?? []).map(norm).map((x) => WEATHER[x]).find(Boolean);
  const t = (st.fields ?? []).map(norm).map((x) => TERRAIN[x]).find(Boolean);
  const side = (arr) => { const s = (arr ?? []).map(norm); return { isReflect: s.includes("reflect"), isLightScreen: s.includes("lightscreen"), isAuroraVeil: s.includes("auroraveil") }; };
  const mineSide = side(st.your_side), theirSide = side(st.opponent_side);
  return new C.Field({ weather: w, terrain: t, attackerSide: attackerIsMe ? mineSide : theirSide, defenderSide: attackerIsMe ? theirSide : mineSide });
}

/** {min,max} as fractions of the defender's CURRENT hp, plus the move's effective type. */
export function hit(att, def, moveId, fld) {
  if (!C || !att || !def) return null;
  const n = moveName(moveId);
  if (!n) return null;
  try {
    const mv = new C.Move(gen, n);
    if (mv.category === "Status") return null;
    const r = C.calculate(gen, att, def, mv, fld);
    const [lo, hi] = r.range();   // handles multi-hit (sums per-hit min / max)
    return { min: lo / def.curHP, max: hi / def.curHP, type: r.move.type.toLowerCase(), raw: [lo, hi] };
  } catch { return null; }
}

export const pct = (x) => `${Math.round(x * 100)}%`;
export function verdict(h) {
  if (!h) return "?";
  if (h.max === 0) return "0% (no effect)";
  const r = `${pct(h.min)}–${pct(h.max)}`;
  if (h.min >= 1) return `${r} = KO`;
  if (h.max >= 1) return `${r} = possible KO`;
  return r;
}

/** Opponent's moves: revealed ones, and the rest of its published random-battle movepool. */
export function oppMoves(opp) {
  const rev = (opp?.revealed_moves ?? []).map(norm);
  const pool = (SETS[norm(opp?.species)]?.moves ?? []).map(norm).filter((m) => !rev.includes(m));
  const atk = (ids) => ids.filter((m) => MOVES[m] && MOVES[m].cat !== "status");
  return { revealed: atk(rev), possible: atk(pool) };
}

export function speedOrder(meP, oppP, st) {
  if (!C || !meP || !oppP) return null;
  const f = (p, sideArr) => {
    let s = p.stats.spe * ({ "-6": 2 / 8, "-5": 2 / 7, "-4": 2 / 6, "-3": 2 / 5, "-2": 2 / 4, "-1": 2 / 3, 0: 1, 1: 1.5, 2: 2, 3: 2.5, 4: 3, 5: 3.5, 6: 4 }[p.boosts.spe ?? 0] ?? 1);
    if (p.status === "par") s *= 0.5;
    if (p.item === "Choice Scarf") s *= 1.5;
    if ((sideArr ?? []).map(norm).includes("tailwind")) s *= 2;
    return Math.floor(s);
  };
  return { me: f(meP, st.your_side), opp: f(oppP, st.opponent_side) };
}
