// failproofai policies for the Unciv (Civilization) track.
// R2 — read only the empire state the agent already saw (lib/unciv/obs.mjs).
// R3 — veto a clear blunder or state facts; never choose the order. Each nudge fires at most once per
//      turn per kind; repeating the same call goes through.
import { customPolicies, allow, deny } from "failproofai";
import { TOOL_ACT, TOOL_END, state, once, dist, hostile, orders } from "./lib/unciv/obs.mjs";

// The game's own score formula on this map (Civilization.calculateScoreBreakdown, Tiny map multiplier 2.24).
const SCORE_FACT = "Score facts (game formula, this map): each city 22, each population 6.7, each owned land tile 2.2, each tech 4, each wonder 40; buildings and social policies count only through the population/tiles/techs they produce.";
const visibleAiCities = (st) => {
  const by = {};
  for (const c of st.visible_foreign_cities) by[c.owner] = (by[c.owner] || 0) + 1;
  return by;
};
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
    if (idle.length) {
      const opts = idle.map((c) => {
        const set = c.can_build.find((b) => b.name === "Settler");
        return `${c.name} (pop ${c.pop}${set ? `, Settler ${set.turns} turns` : ""})`;
      });
      facts.push(`${opts.join(", ")} ${idle.length > 1 ? "are" : "is"} producing NOTHING — an empty queue adds no production this turn.`);
      facts.push(SCORE_FACT);
    }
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
  description: "Deny (once) moving an unescorted settler/worker to where a visible hostile melee unit can reach it on its next move.",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_ACT) return;
    const st = state(ctx); if (!st) return;
    const enemies = hostile(st);
    for (const o of orders(ctx)) {
      if (o.type !== "move") continue;
      const u = st.units.find((x) => x.id === Number(o.unit)); if (!u || u.military) continue;
      const dest = [Number(o.x), Number(o.y)];
      const guarded = st.units.some((m) => m.military && m.strength > 0 && m.pos[0] === dest[0] && m.pos[1] === dest[1]);
      const near = enemies.filter((e) => e.strength > 0 && dist(e.pos, dest) <= 2);   // ancient-era land units move 2: can reach it next enemy turn
      if (guarded || !near.length || !once(ctx, st, `civ-${u.id}`)) continue;
      return deny(`#${u.id} ${u.type} would end next to hostile ${near.map((e) => `${e.owner} ${e.type} @(${e.pos})`).join(", ")} ` +
        `— civilians are captured if an enemy reaches them. Re-send to move anyway.`);
    }
  }),
});

// 6. Illegal city site: say why the game will refuse it, and where the game itself suggests settling.
customPolicies.add({
  name: "civ-settle-check",
  description: "Deny a Found city order the game will reject, with the reason and the game's suggested sites (once per unit per turn).",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_ACT) return;
    const st = state(ctx); if (!st) return;
    for (const o of orders(ctx)) {
      if (o.type !== "unit_action" || !/found ?city/i.test(String(o.action || ""))) continue;
      const u = st.units.find((x) => x.id === Number(o.unit)); if (!u) continue;
      const why = [];
      if (Number(u.moves_left) <= 0) why.push("it has no movement left this turn (it can found next turn)");
      const cities = [...st.cities.map((c) => ({ name: c.name, pos: c.pos })), ...st.visible_foreign_cities.map((c) => ({ name: `${c.owner} ${c.name}`, pos: c.pos }))];
      const close = cities.filter((c) => dist(c.pos, u.pos) <= 3);
      if (close.length) why.push(`${close.map((c) => `${c.name} is ${dist(c.pos, u.pos)} tiles away`).join(", ")} (the game requires more than 3 tiles between cities)`);
      const own = /owner:(\S+)/.exec(u.tile || ""); if (own) why.push(`the tile is inside ${own[1]}'s borders`);
      if (/^(Coast|Ocean|Lake)/.test(u.tile || "")) why.push("the tile is water");
      if (!why.length || !once(ctx, st, `settle-${u.id}`)) continue;
      const sites = (u.suggested_city_sites || []).map((x) => `(${x.pos}) ${dist(x.pos, u.pos)} tiles away`);
      return deny(`Found city for #${u.id} at (${u.pos}) will be rejected by the game: ${why.join("; ")}.` +
        (sites.length ? ` The game's suggested city sites for this settler: ${sites.join(", ")}.` : "") + " Re-send to try anyway.");
    }
  }),
});

// 7. Expansion facts at end of turn (at most every 4 turns, until turn 50): only when no settler is queued or on the map.
customPolicies.add({
  name: "civ-expansion-facts",
  description: "Deny end_turn at most every 4 turns (until turn 50) with city counts and settler build times when no settler is queued or on the map.",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_END) return;
    const st = state(ctx); if (!st || st.game_over || st.turn > 50 || st.turn % 4 !== 0) return;
    if (st.units.some((u) => u.type === "Settler") || st.cities.some((c) => c.producing === "Settler" || (c.queue || []).includes("Settler"))) return;
    const builds = st.cities.map((c) => [c.name, c.can_build.find((b) => b.name === "Settler")]).filter((x) => x[1]);
    if (!builds.length || !once(ctx, st, "expansion")) return;
    const ai = visibleAiCities(st);
    const aiTxt = Object.keys(ai).length ? Object.entries(ai).map(([k, v]) => `${k} ${v}`).join(", ") : "none visible yet";
    return deny(`Expansion facts: you have ${st.cities.length} cities; foreign cities you can see: ${aiTxt}. No settler is queued or on the map. ` +
      `Settler build time: ${builds.map(([n, b]) => `${n} ${b.turns} turns${b.gold_cost != null ? ` (or ${b.gold_cost} gold; you have ${st.gold})` : ""}`).join(", ")}. ` +
      SCORE_FACT + " Decide, or call end_turn again.");
  }),
});

// 8. Unhappiness facts (the game's own global rules, Gods & Kings GlobalUniques), at most every 3 turns.
const HAPPY_BUILDINGS = ["Temple", "Colosseum", "Circus", "Theatre", "Shrine"];
customPolicies.add({
  name: "civ-unhappiness-facts",
  description: "Deny end_turn at most every 3 turns while empire happiness is negative, with the game's penalty rules and buildable happiness sources.",
  match: pre,
  fn: safe((ctx) => {
    if (ctx.toolName !== TOOL_END) return;
    const st = state(ctx); if (!st || st.game_over || st.happiness >= 0 || st.turn % 3 !== 0) return;
    if (!once(ctx, st, "unhappy")) return;
    const opts = st.cities.flatMap((c) => c.can_build.filter((b) => HAPPY_BUILDINGS.includes(b.name)).map((b) => `${b.name} in ${c.name} ${b.turns} turns`));
    const rule = st.happiness <= -10
      ? "below -10: NO growth, -50% production and no Settlers can be built in any city"
      : "between -1 and -10: -75% growth in all cities (below -10: no growth, -50% production, no Settlers)";
    return deny(`Empire happiness is ${st.happiness}. Game rule: ${rule}. Each new city and each population point adds unhappiness. ` +
      (opts.length ? `Happiness buildings you can build now: ${opts.slice(0, 6).join(", ")}.` : "No happiness building is available right now.") +
      " Decide, or call end_turn again.");
  }),
});
