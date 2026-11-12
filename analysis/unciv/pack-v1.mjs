// failproofai policies for the Unciv (Civilization) track.
// R2 — read only the empire state the agent already saw (lib/unciv/obs.mjs).
// R3 — veto a clear blunder or state facts; never choose the order. Each nudge fires at most once per
//      turn per kind; repeating the same call goes through.
import { customPolicies, allow, deny } from "failproofai";
import { TOOL_ACT, TOOL_END, state, once, dist, hostile, orders } from "./lib/unciv/obs.mjs";

const safe = (fn) => async (ctx) => { try { return (await fn(ctx)) ?? allow(); } catch { return allow(); } };
const pre = { events: ["PreToolUse"] };

// 1. End-of-turn checklist: things the game would otherwise silently waste this turn.
customPolicies.add({
  name: "civ-wasted-turn",
  description: "Deny end_turn once per turn when a city builds nothing, research is unset, or a policy is unspent.",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_END) return;
    const st = state(ctx); if (!st || st.game_over) return;
    const facts = [];
    const idle = st.cities.filter((c) => !c.producing);
    if (idle.length) facts.push(`${idle.map((c) => c.name).join(", ")} ${idle.length > 1 ? "are" : "is"} producing NOTHING — that production is lost every turn.`);
    if (!st.researching && st.researchable.length) facts.push(`No technology is being researched (${st.science_per_turn} science/turn would be wasted).`);
    if (st.can_adopt_policy && st.adoptable_policies.length) facts.push(`You can adopt a social policy now: ${st.adoptable_policies.slice(0, 8).join(", ")}.`);
    const settlers = st.units.filter((u) => u.actions.includes("Found city") && !u.status);
    if (settlers.length) facts.push(`Settler #${settlers.map((u) => u.id).join(", #")} has no orders (a settler that does not found a city produces nothing).`);
    if (!facts.length || !once(ctx, st, "wasted")) return;
    return deny("Before ending the turn: " + facts.join(" ") + " Give the orders you want, or call end_turn again to end anyway.");
  }),
});

// 2. Threat brief: a city with visible hostile military nearby and no garrison, or a damaged city.
customPolicies.add({
  name: "civ-city-threat",
  description: "Deny end_turn once per turn when a city is threatened by visible hostile units and undefended.",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_END) return;
    const st = state(ctx); if (!st || st.game_over) return;
    const enemies = hostile(st);
    const lines = [];
    for (const c of st.cities) {
      const near = enemies.filter((e) => dist(e.pos, c.pos) <= 3);
      if (!near.length || c.garrison) continue;
      const mine = st.units.filter((u) => u.military && u.strength > 0).map((u) => ({ u, d: dist(u.pos, c.pos) })).sort((a, b) => a.d - b.d).slice(0, 3);
      const buy = c.can_build.filter((b) => b.kind === "unit" && b.gold_cost !== null && b.gold_cost <= st.gold).map((b) => `${b.name} ${b.gold_cost}g`);
      lines.push(`${c.name} (hp ${c.hp}/${c.max_hp}, strength ${c.strength}) has NO garrison and ${near.length} hostile unit(s) within 3 tiles: ` +
        near.map((e) => `${e.owner} ${e.type} str ${e.strength} @(${e.pos}) ${dist(e.pos, c.pos)} tiles away`).join("; ") + "." +
        (mine.length ? ` Your nearest military: ${mine.map((m) => `#${m.u.id} ${m.u.type} ${m.d} tiles`).join(", ")}.` : " You have no military units.") +
        (buy.length ? ` Units you can buy there now with your ${st.gold} gold: ${buy.join(", ")}.` : ""));
    }
    if (!lines.length || !once(ctx, st, "threat")) return;
    return deny("THREAT: " + lines.join(" ") + " Decide how to respond, or call end_turn again to end anyway.");
  }),
});

// 3. Losing attack: the game's own battle preview says this attack kills or cripples your unit.
customPolicies.add({
  name: "civ-losing-attack",
  description: "Deny an attack order once when the game's battle preview says it loses.",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_ACT) return;
    const st = state(ctx); if (!st) return;
    for (const o of orders(ctx)) {
      if (o.type !== "attack") continue;
      const u = st.units.find((x) => x.id === Number(o.unit)); if (!u) continue;
      const a = (u.attack_options || []).find((t) => t.target[0] === Number(o.x) && t.target[1] === Number(o.y)); if (!a) continue;
      const toMe = Number(a.expected_damage_to_you), toIt = Number(a.expected_damage_to_defender);
      const kills = toIt >= Number(a.defender_hp);
      const dies = toMe >= u.hp;
      const bad = dies || (!kills && toMe >= 0.6 * u.hp && toMe > toIt);
      if (!bad || !once(ctx, st, `atk-${u.id}-${o.x}-${o.y}`)) continue;
      return deny(`Battle preview for #${u.id} ${u.type} (hp ${u.hp}) attacking ${a.defender} (hp ${a.defender_hp}): ` +
        `about ${toIt} damage to it, ${toMe} to you — ${dies ? "your unit would likely DIE" : "it survives and you take most of the damage"}. ` +
        "Re-send the same act call to attack anyway.");
    }
  }),
});

// 4. Last defender leaving a threatened city.
customPolicies.add({
  name: "civ-last-defender",
  description: "Deny moving the only garrison out of a city with visible hostile military nearby (once).",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_ACT) return;
    const st = state(ctx); if (!st) return;
    const enemies = hostile(st);
    for (const o of orders(ctx)) {
      if (o.type !== "move") continue;
      const u = st.units.find((x) => x.id === Number(o.unit)); if (!u || !u.military) continue;
      const c = st.cities.find((c) => c.pos[0] === u.pos[0] && c.pos[1] === u.pos[1]); if (!c) continue;
      const near = enemies.filter((e) => dist(e.pos, c.pos) <= 3);
      if (!near.length || !once(ctx, st, `leave-${u.id}`)) continue;
      return deny(`#${u.id} ${u.type} is the garrison of ${c.name}, and ${near.length} hostile unit(s) are within 3 tiles ` +
        `(${near.map((e) => `${e.type} str ${e.strength}`).join(", ")}). Moving it leaves the city empty. Re-send to move anyway.`);
    }
  }),
});

// 5. Unescorted civilian walking into danger.
customPolicies.add({
  name: "civ-civilian-danger",
  description: "Deny moving a settler/worker to within 2 tiles of a visible hostile unit (once).",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_ACT) return;
    const st = state(ctx); if (!st) return;
    const enemies = hostile(st);
    for (const o of orders(ctx)) {
      if (o.type !== "move") continue;
      const u = st.units.find((x) => x.id === Number(o.unit)); if (!u || u.military) continue;
      const dest = [Number(o.x), Number(o.y)];
      const near = enemies.filter((e) => dist(e.pos, dest) <= 2);
      if (!near.length || !once(ctx, st, `civ-${u.id}`)) continue;
      return deny(`#${u.id} ${u.type} would end next to hostile ${near.map((e) => `${e.owner} ${e.type} @(${e.pos})`).join(", ")} ` +
        `— civilians are captured if an enemy reaches them. Re-send to move anyway.`);
    }
  }),
});
