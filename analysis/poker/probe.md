# Poker probe — PokerTH heads-up, Claude Haiku 5.5, bare vs failproofai (2026-11-12)

20 sessions per arm × 50 hands = 10 duplicate decks × 2 seat orders, with both arms on the same decks and run concurrently. The opponent is PokerTH 1.1.2's own computer player. Blinds are 10/20 and stacks are 100 bb. Policy pack: probe v1 (`policies/poker/poker-policies.mjs`): facts brief + free-check veto.

## Results
| arm | sessions (valid) | hands | bb/100 | 95% CI (bootstrap over decks) | mean net bb / session | hook events |
|---|---|---|---|---|---|---|
| baseline | 20 (20) | 907 | +10.0 | −23.0 … +46.3 | +4.5 | 0 |
| policy | 20 (20) | 875 | +46.9 | −7.4 … +96.0 | +20.5 | 6188 |

Paired by deck (10 complete duplicate pairs): policy − baseline = **+25.6 bb/100**. The 95% CI is −29.4 … +81.7, and policy won 5 of the 10 decks. That is **not significant at this n**, as expected for 1,800 hands. Per-session net varies by about ±100 bb.

## Mistake taxonomy
The taxonomy uses only what the player saw. Rates are per 100 decisions (count in brackets); full output is in `taxonomy-probe.md`.

| type | baseline | policy |
|---|---|---|
| tight fold (folding while getting the price, even vs a strong range) | **7.37 (203)** | **1.15 (35)** |
| missed value (checking a very strong hand postflop) | **3.31 (91)** | **0.63 (19)** |
| loose call (below the price vs any range) | 0.29 (8) | 0.07 (2) |
| folded a top-25% hand to a small raise | 0.18 (5) | 0 |
| bluff-raise with a weak hand on turn/river | 0.04 (1) | 0.16 (5) |

Action mix: baseline folds 17% / raises 10%; policy folds 12% / raises 17%. Bare Haiku's main leak is passivity: it over-folds and under-bets strong hands. Those are exactly the decisions where the pot-odds and equity facts apply. Illegal or nonsensical actions are almost nonexistent: 1 invalid action in 2,753 decisions, and 0 folds when checking was free. The hard veto therefore never fired.

## Cost (notional, Haiku 5.5)
| arm | per 50-hand session | per hand | wall time per session |
|---|---|---|---|
| baseline | $0.063 | $0.0014 | 2.8 min |
| policy | $0.13 | $0.0030 | 4.7 min |

A full report of 300 sessions per arm (about 15k hands each) would cost about $60 notional. 15k hands per arm resolves about 15–20 bb/100.

## Caveats
- The scorer's equity figures come from the same family of calculation as the policy facts. "Mistakes down" is therefore partly "followed the facts"; the bb/100 result is the independent check.
- bb/100 has a large variance. The first 12 sessions read +96 bb/100; the full 40 read +26.
- The opponent busted in 3 sessions, which ends those sessions early at +100 bb. The analysis reports both bb/100 and net per session.
