### Pokémon — split `report`

| arm | battles (valid/total) | win rate | 95% CI | mean turns | wasted/battle | invalid choices/battle | stopped early | scorer mismatches |
|---|---|---|---|---|---|---|---|---|
| baseline | 30/30 | 23/30 = 77% | 59%–88% | 18.4 | 0.23 | 0.00 | 0 | 0 |
| policy | 30/30 | 22/30 = 73% | 56%–86% | 19.5 | 0.37 | 0.00 | 0 | 0 |

| margin metric | baseline mean | policy mean | diff (policy−baseline) | 95% bootstrap CI |
|---|---|---|---|---|
| your Pokémon left at the end (0–6) | 2.63 | 2.20 | -0.43 | -1.33 … +0.53 |
| opponent Pokémon KO'd (0–6) | 5.53 | 5.60 | +0.07 | -0.37 … +0.53 |
| your team HP left (0–1) | 0.21 | 0.20 | -0.01 | -0.11 … +0.09 |
| wasted moves | 0.23 | 0.37 | +0.13 | -0.20 … +0.50 |

**Policy firings (policy)**

- `.failproofai-project/pk-matchup-brief:instruct`: 662
- `.failproofai-project/pk-resisted-attack:deny`: 4
- `.failproofai-project/pk-pointless-status:deny`: 2
- `.failproofai-project/pk-switch-into-weakness:deny`: 1
- `.failproofai-project/pk-immune-move:deny`: 1
