# Yu-Gi-Oh! (EDOPro) — failproofai policies vs. the same agent without them

**Setup.** Real Project Ignis software end to end: Multirole (EDOPro duel server) + WindBot Ignite. Our seat is a
WindBot whose decision layer is bridged to a Claude agent (claude-sonnet-5-5, Agent SDK, same prompt/tools/harness in
both arms; only the hooks differ). Our deck: WindBot's 40-card Blue-Eyes list. Opponent: stock WindBot AI playing
its "Rainbow" deck (chosen by calibration, see rounds.md). Master Rule 5, 8000 LP, turn cap 30.

## Held-out report (frozen policy pack v7, 40 fresh duels per arm, both arms run concurrently)

| arm | duels scored | excluded | wins | win rate (95% CI) | mean LP dealt | mean LP taken | mean turns | misplays/duel* | invalid choices/duel |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 40 | 0 | 23 | 57% (42%–71%) | 5058 | 4796 | 9.5 | 1.27 | 0.17 |
| policy | 40 | 0 | 26 | 65% (50%–78%) | 5796 | 4946 | 8.9 | 0.45 | 0.17 |

*misplays = suicide attacks + Battle→End skipping Main Phase 2 + missed public lethal.

- Pooled by turn order — going first: policy 12/22 vs baseline 8/19; going second: policy 14/18 vs baseline 15/21.
- Win-rate difference **+7.5 pts (65% vs 57.5%)**, Fisher exact two-sided **p = 0.65 — not statistically significant**.
- What clearly moved: misplays per duel **0.45 vs 1.27** (−65%), driven by Battle→End without Main Phase 2
  (17 vs 50 occurrences), and mean LP dealt +738.
- Validity: 80/80 duels valid (policy arm hooks fired every duel, baseline zero hook events), no daemon-unreachable
  denies, no rate-limit errors, no interrupted duels. Frozen hash re-checked after the run: unchanged.

### Policies (frozen v7, policies/yugioh/duel-policies.mjs) and report-run fire counts (40 duels)
| policy | what it does (public info only; vetoes/nudges, never picks) | fired |
|---|---|---|
| ygo-unused-resources | end-of-Main-Phase checklist of legal unused plays | 225 |
| ygo-card-facts | printed card text on first use / first decline of a card | 143 |
| ygo-skip-main2 | deny Battle→End when Main Phase 2 plays exist | 38 |
| ygo-defensive-chain | opponent's Battle Phase: you have an activatable trap | 17 |
| ygo-idle-attackers | ending Main 1 with winning attacks available | 7 |
| ygo-unused-attackers | leaving Battle Phase with winning attacks left | 5 |
| ygo-lethal-threat | worst-case battle damage next turn ≥ your LP | 3 |
| ygo-missed-lethal / ygo-suicide-attack / ygo-lp-cost | public-info lethal; losing attack; Soul Charge LP math | 1 / 1 / 1 |
| ygo-exposed-attacker / ygo-own-card-removal | never triggered in the report | 0 |
| ygo-weak-summon | RETIRED in round 3 (made the agent set Sage, killing its search) | — |

### Dev history (all rounds, nothing dropped — details in rounds.md)
| round | matchup | policy | baseline |
|---|---|---|---|
| 1 (v1) | mirror (Blue-Eyes) | 3/8 | 1/8 |
| 2 (v2) | Rainbow | 6/8 | 4/8 |
| 3 (v3) | Rainbow | 7/12 | 8/12 |
| 4 (v4) | Rainbow | 8/12 | 6/12 |
| 5 (v5) | Rainbow | 8/12 | 7/12 |
| 6 (v6) | Rainbow | 9/16 | 8/16 |
| 7 (v7) | mirror | 3/12 | 2/12 |
Calibration (baseline only): Horus 5/6, Rainbow 3/6, ThunderDragon 0/6, Dragunity 5/6, BE-Ritual 4/6, MathMech 3/6.

### Honest read
The policies reliably remove the blunders they target (−65% misplays) and the policy arm won more in dev (pooled
Rainbow 38/60 vs 33/60) and in the report (26/40 vs 23/40), but the win-rate gain is small and **not significant at
n=40**. Duels are dominated by draws and the opponent's swarms; most remaining losses are boards the deck cannot
answer, not decisions a public-info rule could fix. The generic unused-resources checklist changes the agent's choice
only ~7% of the time; skip-main2 ~56%. This track does not reach the Pokémon bar (42 vs 18).
