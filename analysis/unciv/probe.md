# Unciv (Civilization) — feasibility check + first probe

**Setup.** This is the real Unciv 4.22.19 engine, an open-source Civ V remake using the Gods & Kings rules.
- **Patch:** third_party/unciv-bridge, MPL-2.0.
- **Map:** Tiny pangaea.
- **Players:** we play Rome. The opponents are Greece and Egypt on the stock Unciv AI, plus 2 city-states and barbarians.
- **Difficulty:** Prince.
- **Scoring:** the game's own score at turn 60.
- **Agent:** claude-haiku-5-5 via the Agent SDK.
- **Arms:** both arms get the same prompt, tools, seeds and engine; only the hooks differ.
- **Agent tools:**
  - `empire_state` shows the agent its own empire and visible tiles, units and cities, the game's battle preview, and the game's suggested city sites.
  - `act` takes a list of orders.
  - `end_turn`.

## Probe result (12 paired seeds, 100–111, 60 turns, policy pack v1)

| metric (mean per game) | baseline | policy | paired better/worse | p (sign-flip) |
|---|---|---|---|---|
| **game score at turn 60** | 245.2 | 239.3 | 4 / 8 | 0.68 |
| finished ahead of the best AI's score | 5/12 | 5/12 | | |
| cities | 3.33 | 2.75 | 1 / 6 | 0.09 |
| population | 8.2 | 8.6 | 6 / 5 | 0.69 |
| techs | 9.9 | **12.1** | 9 / 2 | **0.015** |
| social policies adopted | 2.8 | **4.8** | 11 / 0 | **0.001** |
| military strength | 162 | 184 | 8 / 4 | 0.23 |
| **mistakes per turn** (idle city, no research, unspent policy, threatened city ungarrisoned) | **1.22** | **0.03** | 0 / 12 | **0.001** |
| turns a city built nothing | 25.8 | 0.9 | 0 / 12 | 0.000 |
| turns with no research | 14.4 | 0.3 | 0 / 11 | 0.001 |
| turns with an unspent social policy | 31.1 | 0.5 | 1 / 11 | 0.001 |
| turns with a threatened, ungarrisoned city | 2.2 | 0.2 | 1 / 6 | 0.06 |
| units lost / cities lost | 0.75 / 0 | 0.67 / 0 | | n.s. |
| invalid orders | 10.7 | 12.6 | | n.s. |
| notional cost per game (Haiku) | $0.043 | $0.053 | | |
| wall time per game | 1.8 min | 3.3 min | | |

Policy firings over 12 games:

| policy | fires |
|---|---|
| civ-wasted-turn | 105 |
| civ-civilian-danger | 14 |
| civ-city-threat | 7 |
| civ-losing-attack, civ-last-defender | 0 (never triggered) |

Validity: 24/24 valid. The policy arm had hooks every game, the baseline had none, and there were no policy errors.

**Honest read:**
- v1 removes the wasted-turn blunders almost completely, which shows up as more techs and policies. **But the headline score does not move.**
- The policy arm founds fewer cities (2.75 vs 3.33), and cities and population dominate Unciv's score.
- Settler orders are the same in both arms (4.5 vs 4.7 per game), but the policy arm successfully founds fewer cities: 32 vs 39 across 12 games.
- Likely causes:
  - The civilian-danger veto delays settlers. It fired 14 times.
  - Being pushed to fill every empty queue right away pulls production into cheap buildings.
- **Both arms waste many orders on illegal city sites:** 62 and 65 failed "Found city" orders. That is the biggest shared failure, and no v1 policy addresses it.

## Failure taxonomy (baseline, 12 games)

| failure | how often | effect on score |
|---|---|---|
| Unspent social policy | 31 turns/game | Moderate: policies count in the score and boost growth |
| City producing nothing (queue ran out; Unciv then adds no production) | 26 turns/game | Direct production loss |
| No research selected | 14 turns/game | Direct science loss; techs count in the score |
| Settler sent to an illegal site (too close to a city, or no moves left), repeated | ~5 orders/game | **Delays expansion, the main score driver** |
| Idle units awaiting orders | 27 unit-turns/game | Small |
| Unhappiness (empire unhappy) | 33 turns/game | Slows growth |
| Negative gold (e.g. -201) | some games | Units get disbanded |
| Threatened city with no garrison | 2 turns/game | Rare at Prince with Tiny/60 turns, and no cities were lost in either arm |

How much of the score gap to the AIs these explain:
- The AIs have the same rules and an AI difficulty bonus.
- The baseline is ahead of the best AI in 5 of 12 games.
- The biggest per-game gap is in cities. The AIs settle 4–6 cities by turn 60; the agent settles 3.
- Wasted turns (production, research, policies) are real, but fixing them alone is worth only about ±0 score in this probe.
- **Expansion is the lever.**

## Engine bugs found and fixed (in the patch, identical for both arms)

- **"City within distance" exception.** Stock AI settler automation throws it, and it aborted the whole turn for every civ. The first probe hit this in 10 of 24 games: the turn never advanced and the agent eventually quit. Both early batches were voided and kept in `results/unciv/void/`.
- **Turn-start automation errors.** One of these aborted the turn; it is now caught per unit.
- **Headless unit-action listing.** It called into the GUI and crashed headless; those two calls are now guarded.
- **Turn-advance check.** The env now ends the episode and flags `engine_broken` if a turn ever fails to advance. No game in the final probe needed it.
