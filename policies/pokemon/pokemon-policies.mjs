// failproof-arcade — Pokémon Showdown policy pack (vs Foul Play).
//
// R2: inputs are the tool call, visible_state.json (exactly what the agent was last
//     shown), and public data: type chart / Pokédex / published random-battle sets and
//     @smogon/calc. Never the engine.
// R3: facts, vetoes and warnings only. HARD vetoes are reserved for choices that
//     certainly do nothing; judgement calls are SOFT (repeat the call to override).
// Every fn is wrapped: a policy error allows, never blocks the game.
import { customPolicies, deny, instruct, allow } from "failproofai";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { MOVES, norm, mult, defenderTypes, immunity, visible } from "./lib/pokemon/know.mjs";
import * as K from "./lib/pokemon/calc.mjs";

const isTool = (ctx, n) => ctx.toolName === `mcp__pokemon__${n}`;
const memPath = (ctx) => join(ctx.session?.cwd ?? "/tmp", ".pk-policy-mem.json");
const mem = (ctx) => { try { return JSON.parse(readFileSync(memPath(ctx), "utf8")); } catch { return {}; } };
const save = (ctx, m) => { try { writeFileSync(memPath(ctx), JSON.stringify(m)); } catch {} };
const safe = (fn) => async (ctx) => { try { return (await fn(ctx)) ?? allow(); } catch { return allow(); } };
const hpFrac = (hp) => { const s = String(hp ?? ""); if (s.includes("/")) { const [a, b] = s.split("/").map(Number); return b ? a / b : 1; } return Number(s.replace("%", "")) / 100; };

// A veto must always leave the agent something else to do (locked moves, Struggle,
// last Pokémon with one move...). Otherwise it is a deadlock, not advice.
const options = (st) => (st?.available_moves?.length ?? 0) + (st?.must_switch ? 0 : 0) + (st?.available_switches?.length ?? 0);

function softVeto(ctx, st, key, reason) {
  if (options(st) <= 1) return allow();
  const m = mem(ctx), sig = `${st.turn}:${key}`;
  if ((m.vetoed ?? []).includes(sig)) return allow();
  m.vetoed = [...(m.vetoed ?? []).slice(-50), sig]; save(ctx, m);
  return deny(`${reason} (To do it anyway, repeat the exact same call.)`);
}
function hardVeto(st, reason) {
  if (options(st) <= 1) return allow();
  return deny(`${reason} This choice cannot work — pick something else.`);
}

/** Everything the brief and the vetoes need, computed once per decision. */
function analyse(st) {
  const me = st?.your_active, opp = st?.opponent_active;
  if (!me || !opp || !K.available()) return null;
  const meP = K.mon(me, true), opP = K.mon(opp, false);
  if (!meP || !opP) return null;
  const fMe = K.field(st, true), fOpp = K.field(st, false);
  const mine = {};
  for (const m of st.available_moves ?? []) {
    if (m.category === "status") continue;
    const h = K.hit(meP, opP, m.id, fMe);
    if (h) mine[norm(m.id)] = { ...h, prio: m.priority ?? 0 };
  }
  const om = K.oppMoves(opp);
  const theirs = {}, possible = {};
  for (const id of om.revealed) { const h = K.hit(opP, meP, id, fOpp); if (h) theirs[id] = h; }
  for (const id of om.possible) { const h = K.hit(opP, meP, id, fOpp); if (h) possible[id] = h; }
  const spd = K.speedOrder(meP, opP, st);
  const first = spd ? (spd.me > spd.opp ? "you" : spd.opp > spd.me ? "it" : "tie") : "?";
  const oppPrio = om.revealed.filter((id) => (MOVES[id]?.prio ?? 0) > 0);
  const bench = {};
  for (const p of st.your_team ?? []) {
    if (p.active || p.fainted || !st.available_switches?.map(norm).includes(norm(p.species))) continue;
    const bp = K.mon(p, true);
    if (!bp) continue;
    let worst = null;
    for (const id of [...om.revealed, ...om.possible]) {
      const h = K.hit(opP, bp, id, fOpp);
      if (h && (!worst || h.max > worst.h.max)) worst = { id, h, revealed: om.revealed.includes(id) };
    }
    bench[p.species] = worst;
  }
  // Team vs its active: for every healthy Pokémon you have, speed order, your best hit, its worst known hit.
  const team = [];
  for (const p of st.your_team ?? []) {
    if (p.fainted || String(p.hp).startsWith("0")) continue;
    const bp = p.active ? meP : K.mon(p, true);
    if (!bp) continue;
    let mb = null;
    for (const mid of p.moves ?? []) { const h = K.hit(bp, opP, mid, fMe); if (h && (!mb || h.max > mb.h.max)) mb = { id: mid, h }; }
    let tw = null;
    for (const id of [...om.revealed, ...om.possible]) { const h = K.hit(opP, bp, id, fOpp); if (h && (!tw || h.max > tw.h.max)) tw = { id, h, revealed: om.revealed.includes(id) }; }
    const sp = K.speedOrder(bp, opP, st);
    team.push({ s: p.species, active: !!p.active, faster: sp ? sp.me > sp.opp : null, mb, tw });
  }
  const boosted = Object.entries(opp.boosts ?? {}).filter(([, v]) => v > 0);
  return { me, opp, meP, opP, mine, theirs, possible, spd, first, oppPrio, bench, team, boosted };
}

const best = (o) => Object.entries(o).sort((a, b) => b[1].max - a[1].max)[0];

// 1 ── HARD: a move that certainly does nothing (type immunity using the move's REAL type
//      incl. Ivy Cudgel/Tera Blast forms, or an immunity ability the target certainly has).
customPolicies.add({
  name: "pk-immune-move", description: "Hard-veto attacks that certainly do nothing.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "use_move")) return;
    const st = visible(ctx), opp = st?.opponent_active;
    if (!opp || !st.your_decision_needed) return;
    const id = norm(ctx.toolInput?.move), mv = MOVES[id];
    if (!mv || mv.cat === "status") return;
    const a = analyse(st);
    const h = a?.mine[id];
    if (h) {
      // calc already applies type, revealed/most-likely ability and form-dependent types.
      if (h.max === 0 && mult(h.type, defenderTypes(opp)) === 0)
        return hardVeto(st, `${ctx.toolInput?.move} is ${h.type}-type and ${opp.species} (${defenderTypes(opp).join("/")}) is immune to it.`);
      if (h.max === 0 && opp.ability) return hardVeto(st, `${ctx.toolInput?.move} does 0 damage: ${opp.species}'s revealed ability ${opp.ability} blocks it.`);
      return;
    }
    const im = immunity(id, opp);
    if (im.certain && !["ivycudgel", "terablast", "weatherball", "judgment", "multiattack", "revelationdance", "ragingbull", "aurawheel", "technoblast"].includes(id))
      return hardVeto(st, `${ctx.toolInput?.move} will do nothing: ${im.why}.`);
  }),
});

// 2 ── HARD: status/utility moves that certainly fail.
customPolicies.add({
  name: "pk-pointless-status", description: "Hard-veto status/utility moves that certainly fail.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "use_move")) return;
    const st = visible(ctx), opp = st?.opponent_active, me = st?.your_active;
    if (!opp || !me || !st.your_decision_needed) return;
    const id = norm(ctx.toolInput?.move), mv = MOVES[id];
    if (!mv) return;
    const defs = defenderTypes(opp);
    let why = null;
    if (mv.status && mv.target !== "self" && mv.cat === "status" && opp.status) why = `${opp.species} already has a status (${opp.status}); it cannot get another.`;
    else if (mv.status === "par" && mv.type === "electric" && mv.cat === "status" && defs.some((t) => t === "ground" || t === "electric")) why = `${opp.species} (${defs.join("/")}) cannot be paralyzed by ${ctx.toolInput?.move}.`;
    else if ((mv.status === "tox" || mv.status === "psn") && mv.cat === "status" && defs.some((t) => t === "steel" || t === "poison")) why = `${opp.species} (${defs.join("/")}) cannot be poisoned.`;
    else if (mv.status === "brn" && mv.cat === "status" && defs.includes("fire")) why = `${opp.species} is Fire-type and cannot be burned.`;
    else if (id === "leechseed" && defs.includes("grass")) why = `${opp.species} is Grass-type; Leech Seed does not affect it.`;
    else if (mv.flags?.includes("powder") && mv.cat === "status" && defs.includes("grass")) why = `${opp.species} is Grass-type; powder moves do not affect it.`;
    else if (id === "rest" && hpFrac(me.hp) >= 0.999) why = "Rest fails at full HP.";
    else if (id === "sleeptalk" && me.status !== "SLP") why = "Sleep Talk fails unless you are asleep.";
    else if (mv.sideCondition && (st.opponent_side ?? []).map(norm).includes(norm(mv.sideCondition)) && !["spikes", "toxicspikes"].includes(id)) why = `${mv.sideCondition} is already up on the opponent's side.`;
    else if (mv.heal && mv.target === "self" && hpFrac(me.hp) >= 0.999) why = `${ctx.toolInput?.move} heals nothing at full HP.`;
    else if (id === "substitute" && hpFrac(me.hp) <= 0.25) why = "Substitute fails at 25% HP or less.";
    else if (mv.boosts && mv.target === "self" && Object.entries(mv.boosts).every(([k, v]) => v > 0 && (me.boosts?.[k] ?? 0) >= 6)) why = "Those stats are already at +6.";
    if (why) return hardVeto(st, why);
  }),
});

// 3 ── SOFT: an attack that is clearly weaker than another available attack (by damage),
//      unless it KOs, has priority that matters, or pivots.
customPolicies.add({
  name: "pk-weak-attack", description: "Soft-veto an attack clearly weaker than another available attack.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "use_move")) return;
    const st = visible(ctx);
    if (!st?.your_decision_needed) return;
    const a = analyse(st);
    if (!a) return;
    const id = norm(ctx.toolInput?.move), h = a.mine[id];
    const UTIL = ["knockoff", "rapidspin", "mortalspin", "uturn", "voltswitch", "flipturn", "partingshot", "nuzzle", "fakeout", "suckerpunch", "trailblaze", "flamecharge", "icywind", "electroweb", "snarl", "spiritbreak", "lunge", "trop kick".replace(" ", ""), "dragontail", "circlethrow", "clearsmog", "saltcure", "infestation"];
    if (!h || h.min >= 1 || MOVES[id]?.selfSwitch || UTIL.includes(id) || (h.prio > 0 && h.max >= 1)) return;
    const acc = (mid) => { const m = (st.available_moves ?? []).find((x) => norm(x.id) === mid); return (m?.accuracy ?? 100) / 100; };
    const ev = (mid, x) => Math.min(1, (x.min + x.max) / 2) * acc(mid);
    if (h.prio > 0 && a.first !== "you") return;           // priority when slower: a legit chip/finish
    const COND = ["focuspunch", "poltergeist", "suckerpunch", "thunderclap", "upperhand", "dreameater", "lastresort", "belch", "steelbeam", "mindblown", "explosion", "selfdestruct", "finalgambit", "memento", "hyperbeam", "gigaimpact", "blastburn", "frenzyplant", "hydrocannon", "eruption", "waterspout"];
    const ok = (mid) => !COND.includes(mid) && !(MOVES[mid]?.flags ?? []).includes("charge") && !(MOVES[mid]?.flags ?? []).includes("recharge");
    const [bid, bh] = Object.entries(a.mine).filter(([mid]) => ok(mid)).sort((x, y) => ev(y[0], y[1]) - ev(x[0], x[1]))[0] ?? [];
    if (!bh || bid === id) return;
    if ((bh.min >= 1 && acc(bid) >= acc(id)) || ev(bid, bh) > ev(id, h) * 1.5) {
      return softVeto(ctx, st, `weak:${id}`, `${ctx.toolInput?.move} does ${K.verdict(h)} to ${a.opp.species}; ${bid} does ${K.verdict(bh)}.`);
    }
  }),
});

// 4 ── SOFT: switching into a Pokémon the opponent's REVEALED attack KOs or nearly KOs.
customPolicies.add({
  name: "pk-switch-into-ko", description: "Soft-veto a voluntary switch into a revealed attack that KOs/cripples the incoming Pokémon.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "switch")) return;
    const st = visible(ctx);
    if (!st?.your_decision_needed || st.must_switch) return;
    const a = analyse(st);
    if (!a) return;
    const tgt = Object.keys(a.bench).find((s) => norm(s) === norm(ctx.toolInput?.pokemon));
    const w = tgt && a.bench[tgt];
    const safer = Object.entries(a.bench).filter(([s2, w2]) => s2 !== tgt && (!w2 || w2.h.max < 0.4)).map(([s2]) => s2);
    if (w && w.revealed && w.h.max >= 0.6 && safer.length)
      return softVeto(ctx, st, `sw:${norm(tgt)}`, `${tgt} would take ${a.opp.species}'s revealed ${w.id}: ${K.verdict(w.h)} of its HP on the way in. Safer switch-ins (<40% from its known moves): ${safer.join(", ")}.`);
  }),
});

// 5 ── SOFT: staying in to attack when the opponent moves first and its REVEALED attack
//      certainly KOs you, and your attack does not KO it first.
customPolicies.add({
  name: "pk-doomed-attack", description: "Soft-veto attacking when you are certainly KO'd before you move.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "use_move")) return;
    const st = visible(ctx);
    if (!st?.your_decision_needed || !(st.available_switches ?? []).length) return;
    const a = analyse(st);
    if (!a) return;
    const id = norm(ctx.toolInput?.move), h = a.mine[id];
    const myPrio = MOVES[id]?.prio ?? 0;
    const killers = Object.entries(a.theirs).filter(([, x]) => x.min >= 1);
    if (!killers.length) return;
    const theyFirst = a.first === "it" || a.oppPrio.some((p) => a.theirs[p]?.min >= 1);
    if (!theyFirst || myPrio > 0) return;
    const [kid, kh] = killers[0];
    const outs = Object.entries(a.bench).filter(([, w]) => !w || w.h.max < 0.5).map(([s]) => s);
    if (!outs.length) return;   // no safe switch: attacking is as good as anything — no veto
    return softVeto(ctx, st, `doom:${id}`,
      `${a.opp.species} likely moves first (speed ${a.spd.opp} vs your ${a.spd.me}) and its revealed ${kid} does ${K.verdict(kh)} to you — you faint before ${ctx.toolInput?.move ?? "your move"} lands.` +
      (outs.length ? ` Switch-ins taking <50% from its known moves: ${outs.join(", ")}.` : ""));
  }),
});

// 6 ── SOFT: setting up while the opponent can punish it hard this turn.
customPolicies.add({
  name: "pk-unsafe-setup", description: "Soft-veto a setup move when the opponent's known/likely hit takes ≥50% of your HP this turn.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "use_move")) return;
    const st = visible(ctx);
    if (!st?.your_decision_needed) return;
    const id = norm(ctx.toolInput?.move), mv = MOVES[id];
    if (!mv || mv.cat !== "status" || mv.target !== "self" || !mv.boosts || !Object.values(mv.boosts).some((v) => v > 0)) return;
    const a = analyse(st);
    if (!a) return;
    const all = { ...a.possible, ...a.theirs };
    const [wid, wh] = Object.entries(all).sort((x, y) => y[1].max - x[1].max)[0] ?? [];
    if (!wh || wh.max < 0.5) return;
    const rev = !!a.theirs[wid];
    return softVeto(ctx, st, `setup:${id}`,
      `${a.opp.species} ${a.first === "it" ? "moves first and " : ""}${rev ? "has" : "can have (random-battle set)"} ${wid}: ${K.verdict(wh)} of your current HP this turn` +
      (["shellsmash"].includes(id) ? ", and Shell Smash lowers your defenses first." : "."));
  }),
});

// 7 ── SOFT: a voluntary switch that hands a boosted (or boosting) opponent a free turn
//      while your active Pokémon can hurt it now.
customPolicies.add({
  name: "pk-free-turn", description: "Soft-veto passive switches against a boosted opponent you can hit now.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "switch")) return;
    const st = visible(ctx);
    if (!st?.your_decision_needed || st.must_switch) return;
    const a = analyse(st);
    if (!a || !a.boosted.length) return;
    const [bid, bh] = best(a.mine) ?? [];
    if (!bh || bh.max < 0.35) return;
    const killers = Object.entries(a.theirs).filter(([, x]) => x.min >= 1);
    if (killers.length && a.first === "it") return;   // staying means fainting first: switching is reasonable
    const m = mem(ctx); const recent = (m.switches ?? []).filter((t) => t >= st.turn - 2).length;
    m.switches = [...(m.switches ?? []).slice(-10), st.turn]; save(ctx, m);
    return softVeto(ctx, st, `free:${norm(ctx.toolInput?.pokemon)}`,
      `${a.opp.species} is at ${a.boosted.map(([k, v]) => `+${v} ${k}`).join(", ")}; a switch gives it another free turn to boost or hit the switch-in. ` +
      `${a.me.species} can hit it now: ${bid} ${K.verdict(bh)}.` + (recent >= 1 ? ` You have already switched ${recent}× in the last 2 turns.` : ""));
  }),
});

// 1v1 matrix for the endgame: who beats whom, from current HP, best known moves and speed.
function oneVsOne(st) {
  const fMe = K.field(st, true), fOpp = K.field(st, false);
  const opps = (st.opponent_revealed_team ?? []).filter((o) => !o.fainted && !String(o.hp).startsWith("0"));
  const left = 6 - (st.opponent_revealed_team ?? []).filter((o) => o.fainted).length;
  if (left > 3) return null;
  const mine = (st.your_team ?? []).filter((p) => !p.fainted && !String(p.hp).startsWith("0"));
  const rows = [];
  for (const o of opps) {
    const oP = K.mon(o, false); if (!oP) continue;
    const om = K.oppMoves(o);
    const winners = [];
    for (const p of mine) {
      const pP = K.mon(p, true); if (!pP) continue;
      let my = 0; for (const mid of p.moves ?? []) { const h = K.hit(pP, oP, mid, fMe); if (h) my = Math.max(my, (h.min + h.max) / 2); }
      let th = 0; for (const id of [...om.revealed, ...om.possible]) { const h = K.hit(oP, pP, id, fOpp); if (h) th = Math.max(th, (h.min + h.max) / 2); }
      if (!my) continue;
      const tMe = Math.ceil(1 / my), tThem = th ? Math.ceil(1 / th) : 99;
      const sp = K.speedOrder(pP, oP, st); const faster = sp ? sp.me > sp.opp : false;
      if (tMe < tThem || (tMe === tThem && faster)) winners.push(`${p.species}(${tMe}T)`);
    }
    rows.push(`vs ${o.species} ${o.hp}: ${winners.length ? winners.join(", ") : "NONE of yours wins 1v1"}`);
  }
  return rows.length ? `ENDGAME 1v1 (from current HP, best known moves; ${left} opponents left${opps.length < left ? `, ${left - opps.length} unrevealed` : ""}): ${rows.join(" | ")}.` : null;
}

// 8 ── The brief: hard numbers for the upcoming decision. Delivered at battle start
//      (UserPromptSubmit) and after every action (PostToolUse).
function brief(st) {
  const a = analyse(st);
  if (!a) return null;
  const L = [];
  const mine = Object.entries(a.mine).sort((x, y) => y[1].max - x[1].max).map(([id, h]) => `${id} ${K.verdict(h)}${h.prio > 0 ? " (priority)" : ""}`);
  L.push(`FACTS (computed from public info; you decide): YOU ${a.me.species} ${a.me.hp} vs ${a.opp.species} ${a.opp.hp} (L${a.opp.level ?? "?"}).`);
  // OPTIONS: one-turn outcome of every legal action (facts only; the choice is yours).
  const all = { ...a.possible, ...a.theirs };
  const reply = Object.entries(all).sort((x, y) => y[1].max - x[1].max)[0];
  const replyTxt = (h, id) => (h ? `its best known hit ${id}${a.theirs[id] ? "" : "?"} ${K.verdict(h)} to you` : "no known attack");
  const opts = [];
  for (const m of st.available_moves ?? []) {
    const id = norm(m.id), h = a.mine[id];
    if (!h) { opts.push(`${m.id} (status move)`); continue; }
    const youFirst = (m.priority ?? 0) > 0 ? true : a.first === "you";
    const kills = h.min >= 1;
    const accTxt = m.accuracy && m.accuracy < 100 ? ` [${m.accuracy}% acc]` : "";
    if (!youFirst && reply && reply[1].min >= 1) opts.push(`${m.id}${accTxt}: it hits first and its ${reply[0]}${a.theirs[reply[0]] ? "" : "?"} KOs you before you act`);
    else opts.push(`${m.id}${accTxt}: ${youFirst ? "you hit first" : "it hits first"}, ${K.verdict(h)} to it` +
      (kills && youFirst ? " → it faints before acting" : reply ? `; ${replyTxt(reply[1], reply[0])}` : ""));
  }
  for (const [sp, w] of Object.entries(a.bench)) opts.push(`switch ${sp}: takes ${w ? `${w.id}${w.revealed ? "" : "?"} ${K.verdict(w.h)}` : "no known damage"}`);
  if (opts.length) L.push(`OPTIONS — ${opts.join(" | ")}.`);
  const th = Object.entries(a.theirs).sort((x, y) => y[1].max - x[1].max).map(([id, h]) => `${id} ${K.verdict(h)}`);
  const ps = Object.entries(a.possible).sort((x, y) => y[1].max - x[1].max).slice(0, 3).map(([id, h]) => `${id} ${K.verdict(h)}`);
  L.push(`Its revealed attacks vs your HP: ${th.length ? th.join(", ") : "none yet"}.` + (ps.length ? ` Unrevealed but in its set pool: ${ps.join(", ")}.` : ""));
  if (a.spd) L.push(`Speed: you ${a.spd.me} vs it ~${a.spd.opp}${a.opp.item ? "" : " (Scarf unknown)"} → ${a.first === "you" ? "YOU move first" : a.first === "it" ? "IT moves first" : "speed tie"}.` + (a.oppPrio.length ? ` Its priority: ${a.oppPrio.join(", ")}.` : ""));
  const [bid, bh] = best(a.mine) ?? [];
  const killers = Object.entries(a.theirs).filter(([, x]) => x.min >= 1).map(([k]) => k);
  const facts = [];
  if (bh && bh.min >= 1) facts.push(`${bid} KOs it${a.first === "you" ? " before it moves" : ""}`);
  if (killers.length) facts.push(`its ${killers.join("/")} KOs you${a.first === "it" ? " before you move" : ""}`);
  if (facts.length) L.push(`KEY: ${facts.join("; ")}.`);
  // ("?" = move not yet revealed, taken from its published random-battle set pool)
  if (st.can_terastallize && a.me.tera_type && !a.me.terastallized) {
    // What-if: same Pokémon, terastallized.
    const tp = K.mon({ ...a.me, terastallized: a.me.tera_type }, true);
    let tb = null, tw = null;
    if (tp) {
      for (const m of st.available_moves ?? []) { if (m.category === "status") continue; const h = K.hit(tp, a.opP, m.id, K.field(st, true)); if (h && (!tb || h.max > tb.h.max)) tb = { id: m.id, h }; }
      for (const id of [...Object.keys(a.theirs), ...Object.keys(a.possible)]) { const h = K.hit(a.opP, tp, id, K.field(st, false)); if (h && (!tw || h.max > tw.h.max)) tw = { id, h }; }
    }
    const nowW = Object.entries({ ...a.possible, ...a.theirs }).sort((x, y) => y[1].max - x[1].max)[0];
    L.push(`Tera ${a.me.tera_type} available (once per battle): ` + (tb ? `your best hit becomes ${tb.id} ${K.verdict(tb.h)}` : "") +
      (tw ? `; its worst known hit on you ${nowW ? `${nowW[0]} ${K.verdict(nowW[1])} →` : ""} ${tw.id} ${K.verdict(tw.h)}` : "") + ".");
  }
  const rec = (a.opp.revealed_moves ?? []).map(norm).filter((m) => ["recover", "roost", "softboiled", "slackoff", "milkdrink", "moonlight", "morningsun", "synthesis", "shoreup", "strengthsap", "wish"].includes(m));
  if (rec.length && bh && bh.max < 0.5) L.push(`STALL: it has ${rec.join("/")} (heals ~50%); your best hit ${bid} does at most ${K.pct(bh.max)} — you cannot out-damage it with this Pokémon.`);
  if (a.boosted.length) {
    const ko = a.team.filter((t) => t.tw && t.tw.h.min >= 1).map((t) => t.s);
    L.push(`SETUP ALERT: it is at ${a.boosted.map(([k, v]) => `+${v} ${k}`).join(", ")}. It now KOs: ${ko.length ? ko.join(", ") : "none of your team"} (${a.team.length} left).`);
  }
  const eg = oneVsOne(st); if (eg) L.push(eg);
  if (st.must_switch || a.boosted.length || (Object.values(a.theirs).some((x) => x.min >= 1) && a.first === "it")) {
    const rows = a.team.map((t) => `${t.s}${t.active ? "*" : ""}: ${t.faster === null ? "?" : t.faster ? "faster" : "slower"}, hits ${t.mb ? `${t.mb.id} ${K.verdict(t.mb.h)}` : "-"}, takes ${t.tw ? `${t.tw.id} ${K.verdict(t.tw.h)}${t.tw.revealed ? "" : "?"}` : "-"}`);
    L.push(`TEAM vs ${a.opp.species}: ${rows.join(" | ")}.`);
  }
  return L.join(" ");
}

customPolicies.add({
  name: "pk-matchup-brief", description: "Damage/KO/speed facts for the upcoming decision.",
  match: { events: ["PostToolUse", "UserPromptSubmit"] },
  fn: safe((ctx) => {
    if (ctx.eventType === "PostToolUse" && !(isTool(ctx, "use_move") || isTool(ctx, "switch") || isTool(ctx, "battle_state"))) return;
    const st = visible(ctx);
    if (!st?.your_decision_needed) return;
    const b = brief(st);
    if (b) return instruct(b);
  }),
});
