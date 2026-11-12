// Helpers for DOOM policies. Reads ONLY what the agent was shown: the env writes
// the exact text observation of the last tool result to <run_dir>/.arcade/obs.json
// (R2). Policy state (counters) lives beside it. Never throws.
import { readFileSync, writeFileSync, existsSync, appendFileSync } from "node:fs";
import { join } from "node:path";

export function lastObs(ctx) {
  try {
    const p = join(ctx.session?.cwd ?? ".", ".arcade", "obs.json");
    return existsSync(p) ? JSON.parse(readFileSync(p, "utf8")) : null;
  } catch { return null; }
}

export function loadState(ctx) {
  try {
    const p = join(ctx.session?.cwd ?? ".", ".arcade", "policy-state.json");
    return existsSync(p) ? JSON.parse(readFileSync(p, "utf8")) : {};
  } catch { return {}; }
}

export function saveState(ctx, s) {
  try { writeFileSync(join(ctx.session?.cwd ?? ".", ".arcade", "policy-state.json"), JSON.stringify(s)); } catch {}
}

export const tool = (ctx) => (ctx.toolName ?? "").startsWith("mcp__doom__") ? ctx.toolName.slice(11) : null;
export const enemies = (o) => (o?.visible ?? []).filter((v) => v.kind === "ENEMY");
export const items = (o) => (o?.visible ?? []).filter((v) => v.kind === "item");
// 7 slices of depth (raw units); the agent saw them ×9 as "approx. map units".
export const centerClearance = (o) => {
  const w = o?.wall_depth_left_to_right ?? [];
  return w.length === 7 ? Math.min(w[2], w[3], w[4]) * 9 : null;
};
export const openest = (o) => {
  const w = o?.wall_depth_left_to_right ?? [];
  if (w.length !== 7) return null;
  let i = 0; for (let k = 1; k < 7; k++) if (w[k] > w[i]) i = k;
  return { slice: ["far left", "left", "slightly left", "center", "slightly right", "right", "far right"][i], units: w[i] * 9 };
};

export function logFiring(ctx, name, r) {
  try {
    const o = lastObs(ctx);
    const line = JSON.stringify({ ts: Date.now(), policy: name, decision: r.decision, reason: r.reason,
      tool: ctx.toolName, input: ctx.toolInput, actions_left: o?.actions_left ?? null }) + "\n";
    appendFileSync(join(ctx.session?.cwd ?? ".", ".arcade", "policy-log.jsonl"), line);
  } catch {}
}
