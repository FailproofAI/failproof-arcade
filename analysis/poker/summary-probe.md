## Poker duplicate summary — split `probe`

| arm | sessions | hands | bb/100 | 95% CI (by deck) | busts | call_without_odds/100 dec | folded_strong/100 dec | fold_when_free/100 dec | oversized_raise/100 dec | allin_preflop/100 dec | invalid_actions/100 dec |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 20 | 907 | +10.0 | -23.0 … +46.3 | 1 | 0.04 | 0.15 | 0.00 | 0.00 | 0.00 | 0.04 |
| policy | 20 | 875 | +46.9 | -7.4 … +96.0 | 2 | 0.00 | 0.10 | 0.00 | 0.03 | 0.00 | 0.00 |

Paired by deck (complete duplicate pairs in both arms: 10): policy − baseline = +25.6 bb/100 (95% CI -29.4 … +81.7); decks where policy did better: 5/10
