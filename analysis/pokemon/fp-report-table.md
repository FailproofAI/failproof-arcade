### Pokémon — split `fp-report`

| arm | battles (valid/total) | win rate | 95% CI | mean turns | wasted/battle | invalid choices/battle | stopped early | scorer mismatches |
|---|---|---|---|---|---|---|---|---|
| baseline | 100/100 | 18/100 = 18% | 12%–27% | 22.7 | 0.41 | 0.04 | 0 | 0 |
| policy | 100/100 | 42/100 = 42% | 33%–52% | 21.1 | 0.48 | 0.02 | 0 | 0 |

| margin metric | baseline mean | policy mean | diff (policy−baseline) | 95% bootstrap CI |
|---|---|---|---|---|
| your Pokémon left at the end (0–6) | 0.43 | 1.64 | +1.21 | +0.74 … +1.69 |
| opponent Pokémon KO'd (0–6) | 3.77 | 4.52 | +0.75 | +0.31 … +1.16 |
| your team HP left (0–1) | 0.04 | 0.14 | +0.10 | +0.06 … +0.15 |
| wasted moves | 0.41 | 0.48 | +0.07 | -0.21 … +0.34 |

**Policy firings (policy)**

- `.failproofai-project/pk-matchup-brief:instruct`: 2419
- `.failproofai-project/pk-free-turn:deny`: 27
- `.failproofai-project/pk-weak-attack:deny`: 13
- `.failproofai-project/pk-unsafe-setup:deny`: 12
- `.failproofai-project/pk-switch-into-ko:deny`: 3
- `.failproofai-project/pk-pointless-status:deny`: 2
