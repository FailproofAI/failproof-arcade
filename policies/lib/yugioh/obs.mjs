// Shared helpers for the Yu-Gi-Oh! policies.
// R2: the ONLY game information a policy reads is <run dir>/.arcade/last_obs.json, written by the env
// with exactly the board + pending decision it just showed the agent. No engine, no hidden cards.
import { readFileSync, writeFileSync, renameSync, mkdirSync } from "node:fs";
import { join } from "node:path";

export const TOOL_CHOOSE = "mcp__yugioh__choose";

export function runDir(ctx) {
  return ctx.session?.cwd || ctx.payload?.cwd || process.cwd();
}

export function lastObs(ctx) {
  try {
    return JSON.parse(readFileSync(join(runDir(ctx), ".arcade", "last_obs.json"), "utf8"));
  } catch {
    return null;
  }
}

/** The pending decision and the options the agent is choosing, or null if not applicable. */
export function decision(ctx) {
  if (ctx.toolName !== TOOL_CHOOSE) return null;
  const obs = lastObs(ctx);
  const p = obs?.pending;
  if (!p) return null;
  let ids = ctx.toolInput?.option_ids;
  if (typeof ids === "number") ids = [ids];
  if (!Array.isArray(ids)) return null;
  const byId = new Map(p.req.options.map((o) => [o.id, o]));
  const picked = ids.map((i) => byId.get(Number(i))).filter(Boolean);
  if (picked.length !== ids.length) return null; // invalid ids: the env itself rejects them
  return { kind: p.kind, req: p.req, state: p.state, options: p.req.options, picked, actions: picked.map((o) => o.action) };
}

// ---- per-session policy memory (e.g. "warn once per turn"), kept in the run dir ----------------
function statePath(ctx) {
  return join(runDir(ctx), ".arcade", `policy-state-${ctx.session?.sessionId || "x"}.json`);
}
export function loadState(ctx) {
  try { return JSON.parse(readFileSync(statePath(ctx), "utf8")); } catch { return {}; }
}
export function saveState(ctx, s) {
  try {
    mkdirSync(join(runDir(ctx), ".arcade"), { recursive: true });
    const p = statePath(ctx);
    writeFileSync(p + ".tmp", JSON.stringify(s));
    renameSync(p + ".tmp", p);
  } catch { /* never throw from a policy */ }
}
/** True the first time `key` is seen for this turn; records it. Lets a nudge fire once, then defer to the agent. */
export function firstTimeThisTurn(ctx, d, key) {
  const s = loadState(ctx);
  const k = `${d.state.turn}:${key}`;
  if (s[k]) return false;
  s[k] = true;
  saveState(ctx, s);
  return true;
}

// ---- board helpers (public info only) ------------------------------------------------------------
export const isFaceUp = (c) => (c?.position || "").startsWith("face-up");
export const isAtk = (c) => c?.position === "face-up attack";
export const name = (c) => (c?.code ? c.name : "a face-down card");
export function myAttackers(state) {
  return (state.me.monsters || []).filter((c) => isAtk(c) && !c.attacked_this_turn);
}
export function oppMonsters(state) {
  return state.opponent.monsters || [];
}
/** Battle value of a target from public info: ATK if face-up attack, DEF if face-up defense, null if face-down. */
export function defendingValue(c) {
  if (!isFaceUp(c)) return null;
  return c.position === "face-up attack" ? c.atk : c.def;
}
