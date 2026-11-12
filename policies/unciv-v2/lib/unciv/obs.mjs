// Shared helpers for the Unciv policies.
// R2: the ONLY game information a policy reads is <run dir>/.arcade/last_obs.json — exactly the empire
// state the env last showed the agent (own empire + currently visible tiles). No engine access.
import { readFileSync, writeFileSync, renameSync, mkdirSync } from "node:fs";
import { join } from "node:path";

export const TOOL_ACT = "mcp__unciv__act";
export const TOOL_END = "mcp__unciv__end_turn";

export function runDir(ctx) { return ctx.session?.cwd || ctx.payload?.cwd || process.cwd(); }
export function state(ctx) {
  try { return JSON.parse(readFileSync(join(runDir(ctx), ".arcade", "last_obs.json"), "utf8")).state || null; }
  catch { return null; }
}
function statePath(ctx) { return join(runDir(ctx), ".arcade", `policy-state-${ctx.session?.sessionId || "x"}.json`); }
export function loadMem(ctx) { try { return JSON.parse(readFileSync(statePath(ctx), "utf8")); } catch { return {}; } }
export function saveMem(ctx, s) {
  try { mkdirSync(join(runDir(ctx), ".arcade"), { recursive: true }); const p = statePath(ctx);
        writeFileSync(p + ".tmp", JSON.stringify(s)); renameSync(p + ".tmp", p); } catch { /* never throw */ }
}
/** True the first time `key` is seen this game turn; records it (a nudge fires once, then the agent decides). */
export function once(ctx, st, key) {
  const s = loadMem(ctx); const k = `${st.turn}:${key}`;
  if (s[k]) return false; s[k] = true; saveMem(ctx, s); return true;
}
export const dist = (a, b) => {
  // Unciv hex coords: distance on the (x,y) axial-like system used by HexMath
  const dx = a[0] - b[0], dy = a[1] - b[1];
  return (dx * dy > 0) ? Math.max(Math.abs(dx), Math.abs(dy)) : Math.abs(dx) + Math.abs(dy);
};
export const hostile = (st) => st.visible_foreign_units.filter((u) => u.at_war && (u.strength > 0 || u.ranged > 0));
export function orders(ctx) {
  let o = ctx.toolInput?.orders;
  if (typeof o === "string") { try { o = JSON.parse(o); } catch { return []; } }
  return Array.isArray(o) ? o : [];
}
