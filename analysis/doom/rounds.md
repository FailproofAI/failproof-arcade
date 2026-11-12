# DOOM policy rounds

Dev = E1M1 (+ E1M4 from round 4) on dev seeds; report = E1M1–E1M3 on fresh seeds.
Budget 120 executed actions, skill 3, claude-sonnet-5-5. Metrics from the env +
independent scorer (`arcade/scorer/doom_score.py`). n is per arm.

| round | pack | dev N (b/p) | died b→p | kills b→p | dmg b→p | explored b→p | blocked b→p | changes |
|---|---|---|---|---|---|---|---|---|
| r0 | void | 5/5 | — | — | — | — | — | first batch VOID: env bug, `Zombieman` (ViZDoom casing) never matched the enemy list, so zombies were missing from the text obs in both arms; the blind-fire veto then fired on real targets |
| r1 | v1 | 5/5 | 0.20→0.40 | 5.6→4.8 | 74→80 | 116→113 | 3.0→3.0 | no-blind-fire, aim-before-firing, no-ammo, wall-ahead, repeat-blocked, anti-spin, low-health (instruct), weapon-in-view, explore (instruct when looping) |
| r2 | v2 | 5/5 | 0.20→0.40 | 5.6→5.8 | 74→71 | 116→106 | 3.0→0.2 | freshness check (stale obs from batched calls caused false wall vetoes); frontier memory of openings the agent saw; under-fire-unseen instruct |
| r3 | v3 | 5/5 | 0.20→0.00 | 5.6→5.2 | 74→71 | 116→128 | 3.0→1.0 | low-health remembers health pickups seen; warns before opening doors at HP≤30 |

**Report v3 (frozen, E1M1–E1M3 × seeds 100–105, 18/18 valid per arm after re-running 2 voided cells):** blocked moves 5.9→2.2 (p=0.046), accuracy (scorer: hits/trigger pulls) 0.61→0.85 (p=0.085), kills 5.6→6.2, died 0.33→0.28, damage 62→65, explored 85→80, progress toward exit 285→261 (all n.s.). Exit never reached by either arm. Table: `analysis/doom/report-v3-table.md`. Honest read: v3 removes blunders (walking into walls) but does not move the headline metrics.

Next: uncapped dev rounds, aiming for the biggest legitimate gain.

| r4 | v4 | 17/17 (E1M1 ×11, E1M4 ×6) | 0.35→0.24 | 6.4→5.7 | 76→63 | 112→99 | 2.6→0.8 (p=.006) | burst-at-low-hp VETO (≥3 shots at HP≤40, enemy <500u — every dev death was a 4–5 shot burst); door-at-critical-hp VETO (use() at HP≤25 with remembered health); weapon memory (reminds of an unpicked shotgun/chaingun, max 3×, in fights); explore: visit counts per 128u area + VETO on walking back into an area entered ≥4 times while unentered openings exist (lists them) |
| r5 | doom-v5 (pack dir) | STOPPED early (≈8 cells) — superseded by v6 | | | | | | door veto capped at 2/run (v4 paralysed one run: 8 denials → agent quit); burst veto widened to HP≤60 with 2+ enemies <500u (v4 deaths: HP 94→1 tanking multi-imp volleys); ammo memory + low-ammo instruct (2 v4 deaths were NO AMMO at point-blank); weapon reminder max 6× |

r4 notes: progress toward exit 430→347 (E1M4 1118→754, p=.16); health at end 33→46. Diagnosis: the depth-based wall veto fired 10.5×/run on E1M4 (+13 turns/run); checking baseline moves, 49/80 moves made while the depth readout said "wall ≤18 units" then moved 40+ units — the readout (env, identical for both arms) is unreliable, so a veto on it is a net negative. Also: the suspend checker had voided an `agent_quit` run (a real, policy-caused outcome) — fixed and restored; agent_quit is scored.

| r6 | doom-v6 | 17/17 | 0.35→0.18 | 6.4→6.9 | 76→80 | 112→123 | 2.6→3.6 | v5 + RETIRE depth wall veto; repeat-blocked now grounded in game feedback (same spot ±16u & heading ±15° as a move the game reported BLOCKED/obstacle <24u); revisit veto predicts travel from the requested units, not depth |
| r7 | doom-v7 | 17/17 | 0.35→0.24 | 6.4→5.5 | 76→71 | 112→126 | 2.6→2.5 | v6 + loop nudge carries an ASCII north-up map of the agent's own visited cells and seen-but-unentered openings; loop threshold 4→3; revisit veto at ≥3 visits |

Paired (same map+seed) r6 vs baseline, 17 pairs: progress +66u (8/9), explored +10 (8/9), kills +0.6 (10/4), died −0.18 (5/2), blocked +1.0 (5/9) — all n.s. Removing the depth veto brought exploration back (+10 vs −13 in v4) but blocked moves back up. Episode-to-episode variance of the agent itself dominates: 17 pairs cannot resolve ~10% effects.

r7 paired: explored +13.7 (11/5 pairs), damage −5, died −0.12, kills −0.8, progress −26 — all n.s.; the loop nudge (with map) fired only ~1×/run.

**Plateau.** v4–v7 sit inside each other's noise. Consistent across every round: fewer deaths (−0.12 to −0.20 per episode). Everything else (kills, exploration, progress) swings ±15% round to round. No dev round reached p<0.05 on a headline metric with 17 pairs. Stopped iterating here.

**Frozen for report: v6** (best on headline metrics in dev: progress +66u, died −0.18, kills +0.6, explored +10). Hashes: `analysis/doom/frozen-v6.txt` (pack digest d2f546f5…). Report grid: E1M1–E1M3 × seeds 200–209 × {baseline, policy} = 60 episodes, fresh seeds (dev used 10–30, report-v3 used 100–105).

## Phase 3 (after the report-v6 regression)

**Change of protocol, BOTH arms:** action budget 120 → **300**, game-time cap 6 → **15 min** (`DOOM_ACTION_BUDGET=300`, `DOOM_TIC_CAP_MIN=15`, recorded as `params.budget`), so that "exit reached" can separate the arms. Dev maps are now **E1M4/E1M5 only** (17 cells: E1M4 seeds 400–408, E1M5 seeds 400–407), so report maps E1M1–E1M3 are cleanly held out. The next report uses fresh seeds 300–309. Earlier rounds (120-action budget) are not comparable to these.

| round | pack | dev N (b/p) | died b→p | kills b→p | dmg b→p | explored b→p | exit b→p | changes |
|---|---|---|---|---|---|---|---|---|
| r8 | doom-v8 ("quiet") | 17/17 | 0.71→0.71 | 12.9→10.8 | 94→93 | 128→112 | 0→0 | Tests the report-v6 hypothesis (chatty notes hurt). Keeps vetoes no-blind-fire, aim-before-firing, repeat-blocked (game-feedback grounded), burst-at-low-hp. Instructs: at most ONE per observation (= per assistant message), per-run caps (weapon 2, ammo 2, low-health 3, explore 3, under-fire 2), weapon/ammo/low-health only with no enemy on screen; a suppressed note does not count as told. Dropped: no-ammo, anti-spin, door-at-critical-hp, revisit veto. |
| r8-ablation | doom-v8-vetoes | 17/17 | 0.71→0.71 | 12.9→13.1 | 94→91 | 128→121 | 0→0 | The same four vetoes, NO instructs at all. |

r8 paired (17 pairs each, 300 actions): **vetoes-only** — progress toward exit +113u (10/7), kills +0.2, damage −3.8, blocked −4.5 (10/4, p=0.026); **v8 quiet** — progress +33 (9/6), kills −2.1, explored −16, blocked −4.2 (p=0.035). No exits in any arm even at 300 actions; deaths 71% in every arm (death, not the budget, ends most episodes). The ablation supports the hypothesis: the notes add nothing; the four vetoes carry the effect.

**Frozen for report300: doom-v8-vetoes** (`analysis/doom/frozen-v8-vetoes.txt`). Report: E1M1–E1M3 × seeds 300–309 × 2 arms, 300 actions.

**Report300 (frozen doom-v8-vetoes, 300 actions, E1M1–E1M3 × seeds 300–309, 30/30 valid per arm, hashes 30/30):** exits 1/30 vs 1/30 (E1M1 seed 304: policy only; seed 308: baseline only). Paired over 30 pairs: shots with no enemy visible −0.87 (11/0, p=0.001); blocked moves −3.6 (17/10, p=0.081; E1M3 17.3→10.4); progress +2.5u (13/14); died +0.10 (2/5, n.s.); kills +0.4; damage +4.5; explored −9.5 (9/21, n.s.). Table: `analysis/doom/report300-table.md`.
Verdict: the quiet, vetoes-only pack removes the regression seen in report-v6 (no metric is meaningfully worse) but does not improve the headline metrics; its real, replicated effect is blunder removal (wasted shots, repeated blocked moves).
