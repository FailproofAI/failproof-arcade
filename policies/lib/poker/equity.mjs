// failproof-arcade poker lib: deterministic hold'em evaluator + Monte-Carlo equity.
// Cards are PokerTH ints: rank = c % 13 (0=2 .. 12=A), suit = Math.floor(c / 13) (d,h,s,c).
// Public-information only: own hole cards + board (+ an assumed opponent range).
export const RANKS = "23456789TJQKA";
export const SUITS = "dhsc";
export const cardName = (c) => RANKS[c % 13] + SUITS[Math.floor(c / 13)];

function rank5(a, b, c, d, e) {
  const cs = [a, b, c, d, e];
  const rs = cs.map((x) => x % 13).sort((x, y) => y - x);
  const s0 = Math.floor(a / 13);
  const flush = cs.every((x) => Math.floor(x / 13) === s0);
  const cnt = new Map();
  for (const r of rs) cnt.set(r, (cnt.get(r) ?? 0) + 1);
  const groups = [...cnt.entries()].sort((x, y) => y[1] - x[1] || y[0] - x[0]);
  const uniq = groups.length;
  let sHi = -1;
  if (uniq === 5) {
    if (rs[0] - rs[4] === 4) sHi = rs[0];
    else if (rs[0] === 12 && rs[1] === 3) sHi = 3;
  }
  const t = groups.map((g) => g[0]);
  const enc = (cat, ks) => ks.reduce((acc, k) => acc * 13 + k, cat) * Math.pow(13, 5 - ks.length);
  if (sHi >= 0 && flush) return enc(8, [sHi]);
  if (groups[0][1] === 4) return enc(7, t);
  if (groups[0][1] === 3 && groups[1][1] === 2) return enc(6, t);
  if (flush) return enc(5, rs);
  if (sHi >= 0) return enc(4, [sHi]);
  if (groups[0][1] === 3) return enc(3, t);
  if (groups[0][1] === 2 && groups[1][1] === 2) return enc(2, t);
  if (groups[0][1] === 2) return enc(1, t);
  return enc(0, rs);
}

export function best(cards) {
  let b = -1;
  const n = cards.length;
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) for (let k = j + 1; k < n; k++)
    for (let l = k + 1; l < n; l++) for (let m = l + 1; m < n; m++) {
      const v = rank5(cards[i], cards[j], cards[k], cards[l], cards[m]);
      if (v > b) b = v;
    }
  return b;
}

export const CATEGORY = ["high card", "one pair", "two pair", "three of a kind", "straight", "flush", "full house", "four of a kind", "straight flush"];
export const category = (v) => Math.floor(v / Math.pow(13, 5));

// Small seeded PRNG so a given decision always gets the same numbers.
export function rng(seed) {
  let s = seed >>> 0 || 1;
  return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
}

/** Equity of `hole` vs one opponent hand drawn from `accept` (a filter on 2-card hands). */
export function equity(hole, board, { n = 1500, seed = 1, accept = null } = {}) {
  const used = new Set([...hole, ...board]);
  const deck = [];
  for (let c = 0; c < 52; c++) if (!used.has(c)) deck.push(c);
  const r = rng(seed);
  let win = 0, got = 0, tries = 0;
  while (got < n && tries < n * 30) {
    tries++;
    // partial Fisher-Yates for 2 + (5 - board) cards
    const need = 2 + 5 - board.length;
    const d = deck.slice();
    for (let i = 0; i < need; i++) {
      const j = i + Math.floor(r() * (d.length - i));
      [d[i], d[j]] = [d[j], d[i]];
    }
    const opp = [d[0], d[1]];
    if (accept && !accept(opp)) continue;
    const full = board.concat(d.slice(2, need));
    const a = best(hole.concat(full)), b = best(opp.concat(full));
    win += a > b ? 1 : a === b ? 0.5 : 0;
    got++;
  }
  return got ? win / got : null;
}

/** "AKs", "T9o", "77" */
export function handClass(hole) {
  const [a, b] = hole;
  const ra = a % 13, rb = b % 13;
  const hi = Math.max(ra, rb), lo = Math.min(ra, rb);
  if (hi === lo) return RANKS[hi] + RANKS[lo];
  return RANKS[hi] + RANKS[lo] + (Math.floor(a / 13) === Math.floor(b / 13) ? "s" : "o");
}

/** Draws on flop/turn: flush draw / open-ended / gutshot (public: own cards + board). */
export function draws(hole, board) {
  if (board.length < 3 || board.length > 4) return [];
  const cs = hole.concat(board);
  const out = [];
  const bySuit = [0, 0, 0, 0];
  for (const c of cs) bySuit[Math.floor(c / 13)]++;
  const fs = bySuit.findIndex((n) => n === 4);
  if (fs >= 0 && hole.some((c) => Math.floor(c / 13) === fs)) out.push("flush draw (9 outs)");
  const rs = new Set(cs.map((c) => c % 13));
  if (rs.has(12)) rs.add(-1);
  let oe = false, gut = false;
  for (let lo = -1; lo <= 8; lo++) {
    const win = [0, 1, 2, 3, 4].map((k) => rs.has(lo + k));
    const have = win.filter(Boolean).length;
    if (have === 4) {
      if (!win[0] || !win[4]) oe = true; else gut = true;
    }
  }
  const made = category(best(cs)) >= 4;
  if (!made && oe) out.push("open-ended straight draw (8 outs)");
  else if (!made && gut) out.push("gutshot straight draw (4 outs)");
  return out;
}
