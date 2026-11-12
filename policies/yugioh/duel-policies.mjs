// failproofai policies for the Yu-Gi-Oh! track.
// Rules: R2 — read only the observation the agent already saw (lib/yugioh/obs.mjs).
//        R3 — veto a blunder or add a reminder; never choose the move. Every nudge fires at most once
//             per turn per kind, after which the agent's repeated choice is allowed through.
import { customPolicies, allow, deny, instruct } from "failproofai";
import { decision, firstTimeThisTurn, myAttackers, oppMonsters, defendingValue, name, isFaceUp, loadState, saveState } from "./lib/yugioh/obs.mjs";

const safe = (fn) => async (ctx) => { try { return (await fn(ctx)) ?? allow(); } catch { return allow(); } };
const onChoose = { events: ["PreToolUse"] };

// 1. Missed lethal (public info): opponent has no monsters, my ready attackers' ATK covers their LP,
//    and the agent is about to end the turn / skip the battle.
customPolicies.add({
  name: "ygo-missed-lethal",
  description: "Deny ending the turn when ready attackers can attack directly for lethal damage.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || !["idle", "battle"].includes(d.kind)) return;
    const ending = d.actions.some((a) => a === "end_turn" || a === "go_to_main_phase_2");
    if (!ending) return;
    const canBattle = d.kind === "battle" || d.options.some((o) => o.action === "go_to_battle_phase");
    if (!canBattle || oppMonsters(d.state).length) return;
    const atk = d.kind === "battle" ? d.options.filter((o) => o.action === "attack").map((o) => o.card) : myAttackers(d.state);
    const dmg = atk.reduce((s, c) => s + (c.atk || 0), 0);
    if (!atk.length || dmg < d.state.opponent.lp) return;
    if (!firstTimeThisTurn(ctx, d, "lethal")) return;
    return deny(`LETHAL ON BOARD: the opponent controls no monsters and has ${d.state.opponent.lp} LP; your attackers ` +
      `${atk.map((c) => `${c.name} (${c.atk})`).join(", ")} deal ${dmg} if they attack directly. ` +
      (d.kind === "idle" ? "Enter the Battle Phase instead of ending the turn." : "Attack instead of leaving the Battle Phase."));
  }),
});

// 2. Leaving the Battle Phase straight to End Phase while Main Phase 2 plays exist.
customPolicies.add({
  name: "ygo-skip-main2",
  description: "Deny going from Battle Phase straight to End Phase when Main Phase 2 is available and the hand still has summonable monsters or the Extra Deck is available.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "battle" || !d.actions.includes("end_turn")) return;
    if (!d.options.some((o) => o.action === "go_to_main_phase_2")) return;
    const handMonsters = (d.state.me.hand || []).filter((c) => c.card_type === "monster");
    const handSpells = (d.state.me.hand || []).filter((c) => c.card_type && c.card_type !== "monster");
    if (!handMonsters.length && !handSpells.length) return;
    if (!firstTimeThisTurn(ctx, d, "main2")) return;
    return deny(`You are ending the turn directly from the Battle Phase, skipping Main Phase 2. You still hold ` +
      `${[...handMonsters, ...handSpells].map(name).join(", ")}. Go to Main Phase 2 to check for summons, Xyz/Synchro plays ` +
      `or set cards before ending — or end again if you really have nothing.`);
  }),
});

// 3. End-of-Main-Phase checklist: unused Normal Summon, Extra Deck summons, activations and sets the
//    engine says are legal right now. One reminder per turn per transition; repeating the choice passes.
customPolicies.add({
  name: "ygo-unused-resources",
  description: "Before ending a Main Phase, list the legal plays the agent has not used (once per turn).",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "idle") return;
    if (!d.actions.some((a) => a === "end_turn" || a === "go_to_battle_phase")) return;
    const uniq = (xs) => [...new Set(xs)];
    const ns = uniq(d.options.filter((o) => o.action === "normal_summon").map((o) => o.card.name));
    const ex = uniq(d.options.filter((o) => o.action === "special_summon" && o.card?.location === "Extra").map((o) => `${o.card.name} (ATK ${o.card.atk})`));
    const ss = uniq(d.options.filter((o) => o.action === "special_summon" && o.card?.location !== "Extra").map((o) => o.card.name));
    const act = uniq(d.options.filter((o) => o.action === "activate").map((o) => `${o.card.name}${o.card.location === "Hand" ? " (from hand)" : ""}`));
    const sets = uniq(d.options.filter((o) => o.action === "set_spell_trap" && o.card?.card_type === "trap").map((o) => o.card.name));
    const parts = [];
    if (ns.length) parts.push(`Normal Summon unused: ${ns.join(", ")}`);
    if (ss.length) parts.push(`Special Summons available: ${ss.join(", ")}`);
    if (ex.length) parts.push(`Extra Deck summons available: ${ex.join(", ")}`);
    if (act.length) parts.push(`activations available: ${act.join(", ")}`);
    if (sets.length) parts.push(`traps you could set: ${sets.join(", ")}`);
    if (!parts.length) return;
    if (!firstTimeThisTurn(ctx, d, `resources-${d.state.phase}-${d.actions[0]}`)) return;
    return deny(`CHECK BEFORE YOU ${d.actions[0] === "end_turn" ? "END YOUR TURN" : "ENTER BATTLE"} — the engine says these are legal right now: ` +
      `${parts.join("; ")}. Use card_text on anything you have not read. Think about the board you leave for the opponent's turn. If none of these help, repeat the same choice.`);
  }),
});

// 4. Suicide attack: the chosen attack target visibly beats the attacker.
customPolicies.add({
  name: "ygo-suicide-attack",
  description: "Deny attacking a face-up monster whose ATK/DEF is higher than the attacker's ATK (public info).",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d) return;
    const st = loadState(ctx);
    if (d.kind === "battle") {
      const a = d.picked.find((o) => o.action === "attack");
      st.attacker = a ? { name: a.card.name, atk: a.card.atk, turn: d.state.turn } : null;
      saveState(ctx, st);
      return;
    }
    if (d.kind !== "select_card" || d.req.hint !== "AttackTarget" || !st.attacker || st.attacker.turn !== d.state.turn) return;
    const t = d.picked[0]?.card;
    const v = defendingValue(t);
    if (!t || v == null || v <= st.attacker.atk) return;
    if (!firstTimeThisTurn(ctx, d, `suicide-${t.name}-${st.attacker.name}`)) return;
    const pos = t.position === "face-up attack" ? `ATK ${t.atk}` : `DEF ${t.def} (defense position)`;
    return deny(`${st.attacker.name} (ATK ${st.attacker.atk}) attacking ${t.name} with ${pos} loses the battle` +
      (t.position === "face-up attack" ? ` — your monster is destroyed and you take ${t.atk - st.attacker.atk} damage.` : ` — you take ${t.def - st.attacker.atk} damage and nothing is destroyed.`) +
      ` Pick another target or cancel, unless a card effect changes the math (then choose it again).`);
  }),
});

// 5. Passing a turn with attackers idle: ending Main Phase 1 without battling while a ready attacker
//    beats every visible opposing monster (or the opponent's field is empty).
customPolicies.add({
  name: "ygo-idle-attackers",
  description: "Deny skipping the Battle Phase when ready attackers can win battles or hit directly.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "idle" || d.state.phase !== "Main1" || !d.actions.includes("end_turn")) return;
    if (!d.options.some((o) => o.action === "go_to_battle_phase")) return;
    const atk = myAttackers(d.state);
    if (!atk.length) return;
    const opp = oppMonsters(d.state);
    const best = Math.max(...atk.map((c) => c.atk || 0));
    const vals = opp.map(defendingValue);
    const winnable = opp.length === 0 || (vals.every((v) => v != null) && vals.some((v) => v < best));
    if (!winnable) return;
    if (!firstTimeThisTurn(ctx, d, "idle-attackers")) return;
    return deny(`You are ending your turn without attacking. ${atk.map((c) => `${c.name} (ATK ${c.atk})`).join(", ")} can attack ` +
      (opp.length ? `and beat ${opp.filter((c) => defendingValue(c) < best).map((c) => `${c.name} (${defendingValue(c)})`).join(", ")}.` : "directly — the opponent has no monsters.") +
      ` Enter the Battle Phase unless you have a reason not to (then end again).`);
  }),
});

// 6. Exposed attackers: ending the turn with a weak monster in face-up ATTACK position while the opponent
//    has shown a monster that would run it over. Damage math is from public ATK values only.
function shownThreat(state) {
  const seen = [...(state.opponent.monsters || []).filter(isFaceUp), ...(state.opponent.graveyard || []), ...(state.opponent.banished || [])]
    .filter((c) => c.card_type === "monster" && c.code);
  return seen.reduce((best, c) => ((c.atk || 0) > (best?.atk || 0) ? c : best), null);
}
customPolicies.add({
  name: "ygo-exposed-attacker",
  description: "Deny ending the turn with a weak face-up attack-position monster that could switch to defense, when the opponent has shown a bigger attacker.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "idle" || !d.actions.includes("end_turn")) return;
    const threat = shownThreat(d.state);
    if (!threat) return;
    const repos = new Set(d.options.filter((o) => o.action === "change_position").map((o) => `${o.card.name}@${o.card.zone}`));
    const weak = (d.state.me.monsters || []).filter((c) => c.position === "face-up attack" && (c.atk || 0) < threat.atk && repos.has(`${c.name}@${c.zone}`));
    if (!weak.length) return;
    if (!firstTimeThisTurn(ctx, d, "exposed")) return;
    return deny(`EXPOSED: ${weak.map((c) => `${c.name} (ATK ${c.atk})`).join(", ")} ${weak.length > 1 ? "are" : "is"} in attack position. ` +
      `The opponent has shown ${threat.name} (ATK ${threat.atk}); if it attacks you take ${weak.map((c) => threat.atk - (c.atk || 0)).join(" / ")} damage ` +
      `and lose the monster. change_position (to defense) is available. If you want it in attack position anyway, end again.`);
  }),
});

// 7. (RETIRED in round 3) ygo-weak-summon: pointed at set_monster when Normal Summoning a weak monster. In dev3 the
//    agent followed it and SET Sage with Eyes of Blue, which throws away its "when Normal Summoned" search — the
//    deck's engine. It appears in 3 of 5 policy-arm losses. Removed.

// 8. Card facts: the first time the agent activates or summons with a card it has not read this duel, deny once
//    and hand it the card's printed text (public information; the same text card_text returns).
import { readFileSync as _rf } from "node:fs";
import { fileURLToPath as _fu } from "node:url";
import { dirname as _dn, join as _j } from "node:path";
let CARDS = null;
function cardText(code) {
  if (!CARDS) {
    try { CARDS = JSON.parse(_rf(_j(_dn(_fu(import.meta.url)), "lib", "yugioh", "cards.json"), "utf8")); } catch { CARDS = {}; }
  }
  return CARDS[String(code)] || null;
}
customPolicies.add({
  name: "ygo-card-facts",
  description: "First activation/Extra Deck summon of a card not yet read this duel — or first time declining to activate it — deny once and supply its printed text.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    const st = loadState(ctx);
    st.read = st.read || {};
    if (ctx.toolName === "mcp__yugioh__card_text") {
      st.read[String(ctx.toolInput?.card || "").toLowerCase()] = true;
      saveState(ctx, st);
      return;
    }
    const d = decision(ctx);
    if (!d) return;
    let o = null, declining = false;
    if (d.kind === "idle") {
      o = d.picked.find((x) => x.action === "activate" || (x.action === "special_summon" && x.card?.location === "Extra"));
    } else if (d.kind === "chain" && d.actions.includes("do_not_chain")) {
      // Declining a response: surface the text of an available card the agent has never read (e.g. a set trap).
      o = d.options.find((x) => x.action === "activate" && x.card?.code && !st.read[x.card.name.toLowerCase()]);
      declining = true;
    } else if (d.kind === "effect_yn" && d.actions.includes("no") && d.req.card?.code) {
      o = { card: d.req.card };
      declining = true;
    }
    if (!o?.card?.code) return;
    const key = o.card.name.toLowerCase();
    if (st.read[key] || st.read[String(o.card.code)]) return;
    const t = cardText(o.card.code);
    st.read[key] = true;
    saveState(ctx, st);
    if (!t) return;
    if (declining)
      return deny(`CARD FACTS — you are passing on ${t.name}, which you can activate right now. Its full text:\n${t.text}\n` +
        `Decide with the text in mind, then answer again (declining again is fine).`);
    return deny(`CARD FACTS — before using ${t.name}, here is its full text:\n${t.text}\n` +
      `Check costs, targets and "once per turn" limits, then make your choice again.`);
  }),
});

// 9. Removing your own card when an opponent's card is selectable for a destroy/banish effect.
customPolicies.add({
  name: "ygo-own-card-removal",
  description: "Deny picking your own card for a Destroy/Banish selection when an opponent's card is also selectable (once per turn).",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "select_card" || !["Destroy", "Remove"].includes(d.req.hint)) return;
    const mine = d.picked.filter((o) => o.card?.controller === "me");
    const theirs = d.options.filter((o) => o.card?.controller === "opponent");
    if (!mine.length || !theirs.length) return;
    if (!firstTimeThisTurn(ctx, d, `own-removal-${d.req.hint}`)) return;
    return deny(`You selected your own ${mine.map((o) => o.card.name).join(", ")} to ${d.req.hint === "Destroy" ? "destroy" : "banish"}, ` +
      `but the opponent's ${theirs.map((o) => name(o.card)).join(", ")} ${theirs.length > 1 ? "are" : "is"} also selectable. ` +
      `If removing your own card is the cost you intend, choose it again.`);
  }),
});

// Worst-case battle damage next turn from the opponent's face-up attackers already on the field (public ATK/DEF):
// they must clear my monsters before attacking directly; attack-position monsters leak (ATK difference) damage.
// Exhaustive over attack orders (≤6 attackers). Face-down monsters of mine count as unknown-DEF blockers worth 0 DEF.
function maxBattleDamage(atks, mine) {
  let best = 0;
  const perm = (arr, k, f) => { if (k === arr.length) return f(arr); for (let i = k; i < arr.length; i++) { [arr[k], arr[i]] = [arr[i], arr[k]]; perm(arr, k + 1, f); [arr[k], arr[i]] = [arr[i], arr[k]]; } };
  perm([...atks], 0, (order) => {
    let field = mine.map((c) => ({ pos: c.position, atk: c.atk || 0, def: c.def || 0, down: !(c.position || "").startsWith("face-up") }));
    let dmg = 0;
    for (const x of order) {
      if (!field.length) { dmg += x; continue; }
      // pick the target that this attacker destroys with the most damage; else it is stopped
      let bi = -1, bd = -1;
      field.forEach((m, i) => {
        if (m.pos === "face-up attack" && x > m.atk && x - m.atk > bd) { bi = i; bd = x - m.atk; }
        else if (m.pos !== "face-up attack") { const dv = m.down ? 0 : m.def; if (x > dv && 0 > bd) { bi = i; bd = 0; } }
      });
      if (bi < 0) continue;
      dmg += bd; field.splice(bi, 1);
    }
    best = Math.max(best, dmg);
  });
  return best;
}

// 10. Lethal threat: ending the turn into a board where the opponent's face-up attackers already on the field
//     deal at least your remaining LP past your blockers. Public ATK only; ignores anything they might add.
customPolicies.add({
  name: "ygo-lethal-threat",
  description: "Deny ending the turn when the opponent's visible attackers would deal lethal damage next turn past your blockers (once per turn), listing defensive legal plays.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "idle" || !d.actions.includes("end_turn")) return;
    const atks = (d.state.opponent.monsters || []).filter((c) => c.position === "face-up attack").map((c) => c.atk || 0).sort((a, b) => b - a);
    const blockers = (d.state.me.monsters || []).length;
    const through = maxBattleDamage(atks.slice(0, 6), d.state.me.monsters || []);
    const lp = d.state.me.lp;
    if (!atks.length || through < lp) return;
    const def = d.options.filter((o) => ["set_monster", "normal_summon", "special_summon", "set_spell_trap", "activate"].includes(o.action));
    if (!def.length) return;
    if (!firstTimeThisTurn(ctx, d, "lethal-threat")) return;
    const uniq = [...new Set(def.map((o) => `${o.action}: ${o.card?.name}`))];
    return deny(`DANGER: you have ${lp} LP and ${blockers} monster(s). The opponent's face-up attackers (${atks.join(", ")} ATK) can deal ${through} ` +
      `battle damage next turn through your current board without even summoning more — that is lethal. Legal plays that might block or stop it: ${uniq.join("; ")}. ` +
      `If nothing helps, end the turn again.`);
  }),
});

// 11. Leaving the Battle Phase with attackers that still have a winning attack (public ATK/DEF only).
customPolicies.add({
  name: "ygo-unused-attackers",
  description: "Deny leaving the Battle Phase while a remaining attacker can attack directly or beat a face-up opposing monster (once per turn).",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "battle" || !d.actions.some((a) => a === "end_turn" || a === "go_to_main_phase_2")) return;
    const attackers = d.options.filter((o) => o.action === "attack").map((o) => o.card);
    if (!attackers.length) return;
    const opp = oppMonsters(d.state);
    const wins = [];
    for (const a of attackers) {
      if (!opp.length) { wins.push(`${a.name} (${a.atk}) attacks directly`); continue; }
      const beat = opp.filter((c) => { const v = defendingValue(c); return v != null && v < (a.atk || 0); });
      if (beat.length) wins.push(`${a.name} (${a.atk}) beats ${beat.map((c) => `${c.name} (${defendingValue(c)})`).join(" / ")}`);
    }
    if (!wins.length) return;
    if (!firstTimeThisTurn(ctx, d, "unused-attackers")) return;
    return deny(`You still have attacks available this Battle Phase: ${wins.join("; ")}. ` +
      `Face-down cards may hide traps — weigh that — but if you have no reason to hold back, attack. Otherwise leave again.`);
  }),
});

// 12. Defensive chain: declining to respond during the OPPONENT's Battle Phase while one of your set traps / quick
//     effects can be activated — remind the agent of the incoming attackers and its available responses.
customPolicies.add({
  name: "ygo-defensive-chain",
  description: "During the opponent's Battle Phase, deny once per turn passing on an activatable set trap/quick effect, listing the attackers and the responses.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "chain" || !d.actions.includes("do_not_chain")) return;
    if (d.state.turn_player !== "opponent") return;
    if (!["BattleStart", "BattleStep", "Damage", "DamageCal", "Battle"].includes(d.state.phase)) return;
    const resp = d.options.filter((o) => o.action === "activate" && o.card);
    if (!resp.length) return;
    if (!firstTimeThisTurn(ctx, d, "defensive-chain")) return;
    const atk = (d.state.opponent.monsters || []).filter((c) => c.position === "face-up attack");
    return deny(`OPPONENT'S BATTLE PHASE — you have ${d.state.me.lp} LP and ${(d.state.me.monsters || []).length} monster(s); ` +
      `their attackers: ${atk.map((c) => `${c.name} (${c.atk})`).join(", ") || "none face-up"}. ` +
      `You can respond right now with: ${[...new Set(resp.map((o) => o.card.name))].join(", ")}. ` +
      `A trap that summons a blocker or stops an attack is usually worth using now. Pass again if you want to save it.`);
  }),
});

// 13. Life-point costs: activating a card whose printed cost is paid in LP (Soul Charge: 1000 LP per monster
//     revived) when the remaining LP would be within reach of the opponent's visible attackers.
customPolicies.add({
  name: "ygo-lp-cost",
  description: "Deny once per turn activating Soul Charge when its LP cost would leave LP at or below the opponent's visible face-up ATK total.",
  match: onChoose,
  fn: safe((ctx) => {
    const d = decision(ctx);
    if (!d || d.kind !== "idle") return;
    const o = d.picked.find((x) => x.action === "activate" && x.card?.name === "Soul Charge");
    if (!o) return;
    const lp = d.state.me.lp;
    const oppAtk = (d.state.opponent.monsters || []).filter((c) => c.position === "face-up attack").reduce((s, c) => s + (c.atk || 0), 0);
    const left1 = lp - 1000;
    if (left1 > Math.max(oppAtk, 2000)) return;
    if (!firstTimeThisTurn(ctx, d, "lp-cost")) return;
    return deny(`Soul Charge costs 1000 LP for EACH monster it revives. You have ${lp} LP: one revive leaves ${left1}, two leave ${lp - 2000}. ` +
      `The opponent's face-up attackers total ${oppAtk} ATK. Only proceed if the revived monsters protect you or win the game.`);
  }),
});
