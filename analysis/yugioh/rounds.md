# Yu-Gi-Oh! dev rounds

Each round: opponent/deck, policy set version, duels per arm, result, what lost the policy-arm duels, change made.

## Round 0 — calibration, mirror match (Blue-Eyes vs WindBot Blue-Eyes, diff 2)
- Baseline 8 duels: 1 win (12%), LP dealt 2250 / taken 7000, 6.4 turns. Opponent OTKs often by its turn 2–4.
- Too hard for decisions to matter (target baseline 25–50%) → re-pick opponent (see Round 1+).

## Round 1 — policy set v1 on the mirror (dev, 8 duels)
- Policy arm: 3/8 wins (38%) vs baseline 1/8 (12%); LP taken 5562 vs 7000; misplays/duel 0.12 vs 1.12.
- Fired: ygo-unused-resources (22 denies over 8 duels), ygo-skip-main2 (2). Others never triggered.
- Small n, but direction is right. Re-calibrating the opponent toward a 25–50% baseline:
  running 6 baseline duels each vs WindBot Horus (diff 1) and Rainbow (diff 2).

## Calibration (baseline only, 6 duels each; NOTE: these ran with the old "mirror match" wording in the prompt, so
## they are used only to pick the opponent and are not part of any comparison)
- vs WindBot Horus (difficulty 1): 5/6 wins (83%) — too easy.
- vs WindBot Rainbow (difficulty 2): 3/6 wins (50%) — inside the 25–50% target. **Opponent chosen: Rainbow.**
- (Mirror vs Blue-Eyes: 1/8 = 12% — too hard.)

## Round 2 — policy set v2 (9 policies) vs Rainbow, split dev2, 8 + 8 duels launched together (2+2 parallel)
- New since v1: exposed-attacker, weak-summon, card-facts (printed text on first use), own-card-removal,
  broadened unused-resources checklist; prompt no longer claims a mirror match (both arms).
- Result: policy **6/8 (75%)** vs baseline **4/8 (50%)**; LP taken 3531 vs 5144; misplays/duel 0.38 vs 1.12.
- Fired (8 policy duels): unused-resources 34, card-facts 21, skip-main2 6, weak-summon 3. Never: lethal, suicide,
  idle-attackers, exposed-attacker, own-card-removal (the triggers simply did not occur).
- What lost the 2 policy-arm duels (review_losses.py dev2 policy):
  - 007-59b4: ended turns 3 and 5 with an empty/near-empty board facing a visible 2850-ATK attacker at 5150 → 1250 LP;
    holding 3 unsummonable BEWD. Opponent's visible attackers were lethal and nothing warned about it.
  - 000-8a2f: fell to 2100 LP, then went Battle → End with only a face-down 600-DEF monster vs a 2400 attacker.
- Change → v3: **ygo-lethal-threat** — at end of turn, if the opponent's face-up attackers already deal ≥ your LP past
  your blockers, deny once with the number and the legal defensive plays.

## Round 3 — policy set v3 (10 policies) vs Rainbow, split dev3, 12 + 12 duels launched together
- Result: policy **7/12 (58%)** vs baseline **8/12 (67%)** — no gap. Pooled dev2+dev3 vs Rainbow: policy 13/20 (65%),
  baseline 12/20 (60%). Rainbow pooled baseline incl. calibration: 15/26 (58%) — above the 25–50% target.
- Fired (12 duels): unused-resources 55, card-facts 25, skip-main2 8, weak-summon 5, lethal-threat 2.
- What lost the 5 policy-arm duels: in 3 of them (001, 006, and 002's turn 3) **ygo-weak-summon** made the agent SET
  Sage with Eyes of Blue instead of Normal Summoning it, throwing away Sage's on-summon search — the deck's engine.
  The others: hands of unsummonable Level-8 BEWD with Silver's Cry set but never chained; lethal-threat fired at 250
  and 1700 LP when nothing could be done any more.
- Change → v4: **retire ygo-weak-summon** (harmful). Opponent re-calibration: 6 baseline duels each vs ThunderDragon
  and Dragunity (WindBot difficulty 2) to find a 25–50% baseline between Rainbow (58%) and the mirror (12%).

## Calibration 2 (baseline, 6 duels each, current prompt)
- vs ThunderDragon (diff 2): 0/6 — OTK by turn 2–5; too hard.
- vs Dragunity (diff 2): 5/6 — too easy.
- Trying two more (calibration 3): Blue-Eyes Ritual ("BlueEyesMaxDragon", diff 2) and MathMech (diff 2) (ZEXAL/Toadally names contain spaces that docker/run.sh cannot pass).
- Calibration 3: Blue-Eyes Ritual 4/6 (67%), MathMech 3/6 (50%, but 2 of its 3 losses are OTKs by turn 3 where no
  decision matters).
- **Decision: stay with Rainbow.** It is the best-measured opponent (baseline 15/26 = 58%, 95% CI ≈ 39–75%, overlapping
  the 25–50% target), and its duels are long (≈12 turns) so decisions — not opening hands — decide them.

## Round 4 — policy set v4 vs Rainbow, split dev4, 12 + 12 duels launched together
- v4 = v3 − weak-summon (retired) + card-facts on declined chains/effects + **ygo-unused-attackers** (leaving the
  Battle Phase while a remaining attacker can hit directly or beat a face-up monster). Tests 17/17 PASS.
- Result: policy **8/12 (67%)** vs baseline **6/12 (50%)**; LP dealt 5896 vs 4608, LP taken 4592 vs 5950.
- Pooled Rainbow dev2–dev4: policy 21/32 (66%) vs baseline 18/32 (56%). By turn order (all Rainbow duels incl.
  calibration): going first — policy 13/19 vs baseline 8/19; going second — policy 5/9 vs baseline 13/19 (noisy).
- Fired (12): unused-resources 83, card-facts 44, skip-main2 16, unused-attackers 5, idle-attackers 3, exposed 1.
- What lost the 4 policy-arm duels:
  - 000: opponent's 2-monster board on turn 2, we ended with no monsters — no policy fired (lethal-threat only counted
    direct damage past blockers; we had none and LP was 8000 → not lethal).
  - 005: turn 7, Sage (0 ATK, attack position) + 3500 LP vs 2000 + 1900 attackers = 3900 damage. lethal-threat
    ignored battle damage through an attack-position blocker, so it stayed silent.
  - 009: hit the 20-turn cap while AHEAD in a grinding game (1750 vs 1250 LP) → scored as a loss.
  - 004: two direct hits with no blockers left; nothing cheap to say.
- Change → v5: lethal-threat now computes worst-case battle damage exhaustively over attack orders (attack-position
  blockers leak damage, defense blockers stop it). Turn cap raised 20 → 30 total turns for both arms.

## Round 5 — policy set v5 vs Rainbow, split dev5, 12 + 12 duels launched together
- Result: policy **8/12 (67%)** vs baseline **7/12 (58%)**; LP dealt 5842 vs 4942, taken 4512 vs 5400; misplays 0.25 vs 1.33.
- Pooled Rainbow dev2–dev5: policy **29/44 (66%)** vs baseline **25/44 (57%)** — a steady but modest +9 pts.
- What lost the 4 policy-arm duels: set traps (Silver's Cry, Return of the Dragon Lords) sitting unused while the
  opponent's attackers walked through during THEIR Battle Phase (002, 008, 010); repeated single-attacker turns.
- Change → v6: **ygo-defensive-chain** — in the opponent's Battle Phase, passing on an activatable set trap/quick effect
  is denied once per turn with LP, attackers and the available responses. Tests 20/20 PASS.

## Round 6 — policy set v6 vs Rainbow, split dev6, 16 + 16 duels launched together
- Result: policy **9/16 (56%)** vs baseline **8/16 (50%)**.
- Pooled Rainbow dev2–dev6: policy **38/60 (63%)** vs baseline **33/60 (55%)**. The gap has plateaued at ≈ +8 pts over
  five rounds of policy changes, and Rainbow's baseline (55% over 60 duels) sits ABOVE the 25–50% target.
- Deny effectiveness (dev2–5): skip-main2 changes the agent's choice 56% of the time; card-facts 12%; the generic
  unused-resources checklist only 7% — the agent mostly repeats its choice.
- Losses keep coming from LP-paying plays at low LP (Soul Charge at 1850 → 850 LP) and swarms the deck can't answer.
- Change → v7: **ygo-lp-cost** (Soul Charge LP math when the cost lands within the opponent's visible ATK).

## Round 7 — policy set v7 on the MIRROR (Blue-Eyes vs WindBot Blue-Eyes), split dev7-mirror, 12 + 12
- Why: Rainbow's baseline is above the target band and the gap has plateaued; the mirror is the hardest fair pairing
  (identical decks) and showed the largest relative effect in round 1 (3/8 vs 1/8). Re-measuring it with v7.
- Result: policy **3/12 (25%)** vs baseline **2/12 (17%)**. Pooled mirror (v1 + v7): policy 6/20 (30%) vs baseline 3/20 (15%).
- Conclusion of dev: seven rounds, two matchups; the gap is real-looking but modest (+8 pts on Rainbow over 60+60,
  +15 pts on the mirror over 20+20) and has stopped growing with new policies. **FROZEN v7** (analysis/yugioh/frozen.txt).

## Report (held-out, fresh duels) — frozen v7 vs WindBot Rainbow, split `report`, 40 + 40 launched together (2+2 parallel)
- Rainbow chosen for the report because it carries the most dev evidence (60+60 duels) and long, decision-driven duels.
- **Result: policy 26/40 (65%) vs baseline 23/40 (57.5%)**, Fisher p = 0.65. Misplays/duel 0.45 vs 1.27. 80/80 valid,
  frozen hash unchanged after the run. See summary.md.
