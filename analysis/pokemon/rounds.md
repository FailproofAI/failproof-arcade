# Pokémon dev rounds (vs Foul Play)

Opponent: pmariglia/foul-play @ 8f541f80 (poke-engine 0.0.48, MCTS, `--search-time-ms 1000`,
parallelism 1), local login patch only. Agent: claude-sonnet-5-5. Format gen9randombattle.
Dev splits `fp-rN`; the report split is separate and uses the frozen pack only.

| round | pack | N base / N pol | baseline win | policy win | gap | changes |
|---|---|---|---|---|---|---|
| r1 (aborted) | v4 | 10 / 6 | 0/10 | 1/6 | — | FP 1000 ms too strong; recalibrating |
| cal | — | 12 base | 1000 ms: 0/10 · 100 ms: 2/12 · 30 ms: 2/12 · **1 ms: 4/12** | — | — | calibration → opponent fixed at FP `--search-time-ms 1` |
| v5a (probe) | v5→v5.1 | — / 12 | 2/12 (FP 30 ms) | 4/12 (FP 30 ms) | +17 pts | calc brief, hard vetoes, doomed-attack (safe-out only), team table, setup alert; stall fact added mid-batch |
| r2 | v5.2 | 20 / 20 | 8/20 (40%) | 6/20 (30%) | −10 | calc brief + team table + setup/stall alerts; deadlock fix (no veto when only one legal option). Vetoes overridden 13/19 → too noisy. Calc audit (V2): 78% of 432 hits inside predicted range, misses mostly pairing noise; spot-check exact |
| r3 | v6 | 20 / 20 | 4/20 (20%) | 8/20 (40%) | +20 | OPTIONS table (one-turn outcome of every legal action), tera what-if, unsafe-setup soft veto, switch-into-KO only when a safer switch exists, weak-attack accuracy-weighted + utility moves exempt, "FACTS … you decide" framing |
| r4 | v7 | 20 / 20 | 3/20 (15%) | 8/20 (40%) | +25 | + pk-free-turn (soft-veto voluntary switch vs a boosted opponent you can hit now) |
| r5 | v8 | 20 / 20 | 6/20 (30%) | 10/20 (50%) | +20 | + ENDGAME 1v1 matrix (≤3 opponents left: which of your Pokémon beat each remaining one, turns-to-KO from calc) |
| r6 | v9 | 20 / 20 | 9/20 (45%) | 6/20 (30%) | −15 | weak-attack: priority-when-slower exempt; charge/conditional moves never proposed as "better". env (both arms): robust move serializer (KeyError 'priority' had broken 1 battle per arm in r4) |
| r7 | v9 | 30 / 30 | 9/30 (30%) | 12/30 (40%) | +10 | no change (more samples for v9) |
| **pooled r3–r7** | v6–v9 | 109 / 109 | 31/109 (28%, CI 21–38) | 44/109 (40%, CI 32–50) | **+12** | Fisher p = 0.087. Gap stopped growing after v6 → plateau; **v9 frozen** |
