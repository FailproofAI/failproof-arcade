# Unciv dev rounds

Setup:
- claude-haiku-5-5, 60 turns, Tiny pangaea, Prince.
- Paired by seed: the baseline and policy arms play the same seeds.
- Score = the game's own score at turn 60.
- p-values are sign-flip tests on paired differences.

| round | pack | seeds | N pairs | baseline score | policy score | gap | pairs better/worse | p | beat best AI (b / p) | API cost |
|---|---|---|---|---|---|---|---|---|---|---|
| probe | v1 | 100–111 | 12 | 245.2 | 239.3 | −5.9 | 4/8 | 0.68 | 5/12 · 5/12 | — |
| r1 | v2 | 200–219 | 20 | 201.9 | **265.7** | **+63.8 (+32%)** | 16/4 | **0.001** | 4/20 · 8/20 | $1.77 |

**Probe (v1).** Mistakes per turn fell 1.22 → 0.03 and techs/social policies went up, but the policy arm founded fewer cities. Cities and population dominate the score, so the score did not improve.

**v2: changes after the probe** (facts only):
- **Score facts.** Every end-of-turn checklist that reports an idle city now includes the game's score formula for this map: city 22, population 6.7, land tile 2.2, tech 4, wonder 40. Each idle city also shows its Settler build time.
- **New `civ-settle-check`.** A "Found city" order the game will reject is denied with the reason: no movement left, a city within 3 tiles, or foreign borders. The denial lists the game's own suggested sites.
- **`civ-civilian-danger` narrowed.** It fires only when a hostile melee unit is within 2 tiles of the destination and no own military unit is standing there.
- **New `civ-expansion-facts`.** At most every 4 turns until turn 50, and only when no settler is queued or on the map, it reports:
  - own city count;
  - visible foreign city count;
  - Settler build time and gold cost.

**r1 result:**
- Cities 2.75 → 3.30.
- Population 7.5 → 9.0.
- Techs 9.0 → 12.1 (p<0.001).
- Social policies 2.7 → 4.6 (p<0.001).
- Mistakes per turn 1.14 → 0.04.
- Unhappy turns 24.7 → 29.0. More cities bring more unhappiness, which is the next target.

Firings over 20 games:

| policy | fires |
|---|---|
| civ-wasted-turn | 209 |
| civ-settle-check | 72 |
| civ-expansion-facts | 27 |
| civ-city-threat | 24 |
| civ-civilian-danger | 16 |
| civ-last-defender | 1 |

**v3 = v2 + `civ-unhappiness-facts`.** At most every 3 turns while happiness is below 0, it states:
- the game's own GlobalUniques rule: −75% growth from −1 to −10; below −10, no growth, −50% production and no Settlers;
- the happiness buildings currently buildable.

Round 2 runs on fresh dev seeds 220–239.

| round | pack | seeds | N pairs | baseline score | policy score | gap | pairs better/worse | p | beat best AI (b / p) | API cost |
|---|---|---|---|---|---|---|---|---|---|---|
| r2 | v3 | 220–239 | 20 | 212.1 | 247.3 | +35.2 | 14/6 | 0.021 | 3/20 · 4/20 | $2.06 |
| r2 (same seeds) | v2 | 220–239 | 20 (r2 baseline) | 212.1 | **261.8** | **+49.7** | 15/5 | **0.005** | 3/20 · 6/20 | $1.16 |

**r2 compares v3 against v2 on the same seeds and the same baseline games.**
- v3's unhappiness facts fired 205 times in 20 games and made the agent **worse**: +35 vs +50 for v2.
- Unhappy turns did not drop (29.9 → 31.0).
- This is the same lesson as DOOM: frequent coaching notes cost more than they add.
- v2 over 40 dev pairs: **+63.8 and +49.7**, both rounds p ≤ 0.005.
- The other add-on (v3) made things worse, so the gap has plateaued.

**Frozen: v2** (`policies/unciv-v2/`, hashes in `analysis/unciv/frozen-v2.txt`).
Report: fresh seeds 1000–1099, 100 pairs.

## Report (held-out): frozen v2, fresh seeds 1000–1099, 100 pairs (200 games)

| metric | baseline | policy | paired better/worse | p |
|---|---|---|---|---|
| **game score at turn 60** | 224.3 | **244.1** (+19.8, +8.8%) | 64/35 | **0.002** |
| finished ahead of the best AI | 23/100 | 26/100 | | |
| cities | 2.93 | 2.97 | 34/30 | 0.79 |
| population | 7.81 | 7.72 | 39/41 | 0.74 |
| techs | 9.77 | **11.83** | 69/17 | **<0.001** |
| military strength | 164 | **187** | 61/33 | **0.001** |
| social policies | 2.78 | **4.52** | 85/2 | **<0.001** |
| mistakes per turn | 0.99 | **0.04** (−96%) | 0/100 | **<0.001** |
| turns with a threatened, ungarrisoned city | 1.96 | **0.89** | 19/44 | **0.004** |
| units lost | 1.04 | 0.79 | | 0.19 |
| unhappy turns | 29.0 | 29.3 | | 0.89 |

**Honest read:** the held-out gain is real but much smaller than in dev (+64 and +50 on 20-pair rounds).
- Dev rounds that pick the best pack overstate the gain.
- On fresh seeds the expansion facts did not produce more cities (2.93 vs 2.97).
- The score gain comes from techs (+2.06 × 4 = +8.2) and owned tiles/wonders. Population was flat.
- The policies reliably remove wasted turns.

**Validity:**
- 200/200 games valid.
- All 100 policy run directories match the frozen hashes. Baseline runs had zero hook events.
- Voided and re-run, kept in `results/unciv/void/report-disturbed/`:
  - 4 policy games interrupted by a host suspend;
  - 4 policy games with one daemon-unreachable deny during an image rebuild;
  - 1 baseline game that hit a headless sound-lookup engine crash (patched);
  - 1 baseline game with a 122 s gap.

Firings over 100 policy games:

| policy | fires |
|---|---|
| wasted-turn | 971 |
| settle-check | 322 |
| expansion-facts | 164 |
| city-threat | 116 |
| civilian-danger | 86 |
| losing-attack | 8 |
| last-defender | 6 |
