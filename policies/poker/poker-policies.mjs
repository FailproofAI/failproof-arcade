// failproof-arcade — poker (PokerTH heads-up) policy pack, v2 (probe v1 + board-sharing wording + opponent
// tendencies counted from the public table log the agent was shown).
//
// R2: inputs are the tool call and visible_state.json (exactly what the agent was last shown:
//     own hole cards, board, pot, bets, stacks, legal actions). Never the deck or the bot's cards.
// R3: FACTS only (hand strength, equity vs stated assumed ranges, pot odds, stack depth). The one
//     hard veto is a choice that is never right: folding when checking is free.
// Every fn is wrapped: a policy error allows, never blocks the game.
import { customPolicies, deny, instruct, allow } from "failproofai";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { equity, handClass, best, category, CATEGORY, draws, cardName } from "./lib/poker/equity.mjs";

const PRE = JSON.parse(readFileSync(new URL("./lib/poker/preflop.json", import.meta.url), "utf8"));
const isTool = (ctx, n) => ctx.toolName === `mcp__poker__${n}`;
const safe = (fn) => async (ctx) => { try { return (await fn(ctx)) ?? allow(); } catch { return allow(); } };
const visible = (ctx) => { try { return JSON.parse(readFileSync(join(ctx.session?.cwd ?? "", "visible_state.json"), "utf8")); } catch { return null; } };
const pct = (x) => `${Math.round(100 * x)}%`;
const memPath = (ctx) => join(ctx.session?.cwd ?? "/tmp", ".poker-policy-mem.json");
const loadMem = (ctx) => { try { return JSON.parse(readFileSync(memPath(ctx), "utf8")); } catch { return { logs: {} }; } };
const saveMem = (ctx, m) => { try { writeFileSync(memPath(ctx), JSON.stringify(m)); } catch {} };
const OPP = "PokerTH AI", ME = "Claude";
const SUIT = { "\u2666": 0, "\u2665": 1, "\u2660": 2, "\u2663": 3 };
const RK = "23456789TJQKA";
const parseCards = (s) => s.split(",").map((t) => t.trim()).filter(Boolean).map((t) => RK.indexOf(t[0] === "1" ? "T" : t[0]) + 13 * (SUIT[t.slice(-1)] ?? 0));

/** Opponent tendencies from the public logs of finished hands (PokerTH log text). */
function oppStats(logs) {
  let hands = 0, preRaise = 0, preVol = 0, facedBet = 0, foldedToBet = 0, postBets = 0;
  const shown = [];
  for (const log of Object.values(logs)) {
    const lines = log.split("\n").map((l) => l.trim()).filter(Boolean);
    hands++;
    let street = 0, board = [], pr = false, pv = false, pendingMyBet = false, oppBetHand = false, shownCards = null;
    for (const l of lines) {
      const fm = l.match(/^--- (Flop|Turn|River) --- \[(.*)\]/);
      if (fm) { street++; board = parseCards(fm[2]); pendingMyBet = false; continue; }
      if (l.startsWith(ME + " bets") || l.startsWith(ME + " is all in")) { pendingMyBet = true; continue; }
      if (!l.startsWith(OPP + " ")) continue;
      const a = l.slice(OPP.length + 1);
      if (pendingMyBet && /^(folds|calls|bets|is all in)/.test(a)) { facedBet++; if (a.startsWith("folds")) foldedToBet++; pendingMyBet = false; }
      if (street === 0 && /^bets|^is all in/.test(a)) { pr = true; pv = true; }
      if (street === 0 && /^calls/.test(a)) pv = true;
      if (street > 0 && /^bets|^is all in/.test(a)) { postBets++; oppBetHand = true; }
      const sm = a.match(/^(shows|has) \[(.*?)\]/);
      if (sm) shownCards = parseCards(sm[2]);
    }
    if (pr) preRaise++;
    if (pv) preVol++;
    if (shownCards && shownCards.length === 2 && board.length === 5 && oppBetHand)
      shown.push(CATEGORY[category(best(shownCards.concat(board)))]);
  }
  return { hands, preRaise, preVol, facedBet, foldedToBet, postBets, shown };
}

/** The hand as the agent saw it: its in-hand log views + the finished-hand tail, overlap removed. */
function mergeLog(cur, tail) {
  const a = cur.split("\n").map((l) => l.trim()).filter(Boolean), b = tail.split("\n").map((l) => l.trim()).filter(Boolean);
  let k = Math.min(a.length, b.length);
  for (; k > 0; k--) if (a.slice(a.length - k).join("\n") === b.slice(0, k).join("\n")) break;
  if (k === 0) { const i = b.findIndex((l) => l === a[a.length - 1]); if (i >= 0) k = i + 1; }
  return a.concat(b.slice(k)).join("\n");
}

function boardShare(hole, board) {
  if (board.length < 3) return "";
  const cnt = {};
  for (const c of board) cnt[c % 13] = (cnt[c % 13] ?? 0) + 1;
  const pairs = Object.values(cnt).filter((n) => n === 2).length, trips = Object.values(cnt).some((n) => n >= 3);
  const holeHits = hole.filter((h) => cnt[h % 13]).length + (hole[0] % 13 === hole[1] % 13 ? 1 : 0);
  if (holeHits > 0) return "";
  if (trips) return " — the three of a kind is ON THE BOARD (your opponent has it too; your cards are only kickers)";
  if (pairs === 2) return " — both pairs are ON THE BOARD (your opponent has them too; your cards are only kickers)";
  if (pairs === 1) return " — that pair is ON THE BOARD (shared with your opponent)";
  return "";
}
const topRange = (p) => (h) => (PRE[handClass(h)]?.top ?? 1) <= p;

customPolicies.add({
  name: "poker-free-check", description: "Hard-veto folding when checking costs nothing.",
  match: { events: ["PreToolUse"] },
  fn: safe((ctx) => {
    if (!isTool(ctx, "act") || String(ctx.toolInput?.action).toLowerCase() !== "fold") return;
    const st = visible(ctx)?.state;
    if (st && st.to_call === 0) return deny("Nothing to call here — checking is free and keeps your cards. Folding now only gives up the pot. Choose again.");
  }),
});

function brief(st, opp) {
  const hole = st.hole, board = st.board ?? [];
  if (!hole || hole.length !== 2) return null;
  const seed = st.hand * 131 + board.length * 17 + st.to_call;
  const L = [];
  const cls = handClass(hole);
  if (board.length === 0) {
    const p = PRE[cls];
    L.push(`FACTS — ${cls}: top ${pct(p.top)} of starting hands; equity vs a random hand ${pct(p.eq)}.`);
  } else {
    const v = best(hole.concat(board)), boardOnly = board.length >= 5 ? best(board) : -1;
    const made = CATEGORY[category(v)] + (board.length >= 5 && v === boardOnly ? " (it is all on the board — you only play the board)" : boardShare(hole, board));
    const dr = draws(hole, board);
    L.push(`FACTS — you hold ${hole.map(cardName).join(" ")} on ${board.map(cardName).join(" ")}: ${made}${dr.length ? "; " + dr.join(", ") : ""}.`);
  }
  const eRand = equity(hole, board, { n: 1200, seed });
  const eTop = equity(hole, board, { n: 1200, seed: seed + 1, accept: topRange(0.4) });
  L.push(`Equity: ${pct(eRand)} vs a random hand, ${pct(eTop)} vs a strong range (top 40% of starting hands).`);
  if (st.to_call > 0) {
    const need = st.to_call / (st.pot + st.to_call);
    L.push(`Pot odds: calling ${st.to_call} into a pot of ${st.pot} needs ≥${pct(need)} equity to break even.`);
  }
  const eff = Math.min(st.my_stack + st.my_bet, st.opp_stack + st.opp_bet);
  L.push(`Effective stack ${eff} (${Math.round(eff / st.bb)} big blinds); stack-to-pot ratio ${(eff / Math.max(st.pot, 1)).toFixed(1)}.`);
  if (opp && opp.hands >= 5) {
    const f = [`Opponent so far (${opp.hands} finished hands): raised preflop ${pct(opp.preRaise / opp.hands)}, played preflop ${pct(opp.preVol / opp.hands)}`];
    if (opp.facedBet) f.push(`folded to your bet/raise ${opp.foldedToBet}/${opp.facedBet} times`);
    if (opp.shown.length) {
      const c = {}; for (const x of opp.shown) c[x] = (c[x] ?? 0) + 1;
      f.push(`hands it showed down after betting: ${Object.entries(c).map(([k, n]) => `${k} ×${n}`).join(", ")}`);
    }
    L.push(f.join("; ") + ".");
  }
  L.push("These are facts, not advice — the decision is yours.");
  return L.join(" ");
}

customPolicies.add({
  name: "poker-facts", description: "Hand strength, equity and pot-odds facts for the upcoming decision.",
  match: { events: ["PostToolUse"] },
  fn: safe((ctx) => {
    if (!(isTool(ctx, "act") || isTool(ctx, "table_state"))) return;
    const v = visible(ctx);
    if (!v?.state || v.over) return;
    const m = loadMem(ctx);
    m.cur ??= {};
    const cur = v.state.log ?? "";
    if (cur.length > (m.cur[v.state.hand] ?? "").length) m.cur[v.state.hand] = cur;
    for (const p of v.state.prev_logs ?? []) m.logs[p.hand] = p.log;
    saveMem(ctx, m);
    const merged = {};
    for (const h of Object.keys(m.logs)) merged[h] = mergeLog(m.cur[h] ?? "", m.logs[h]);
    const b = brief(v.state, oppStats(merged));
    if (b) return instruct(b);
  }),
});
