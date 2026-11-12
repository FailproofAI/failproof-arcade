
### report-v3: all maps

valid runs: baseline 18, policy 18 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 284.56 ± 275.99 | 261.00 ± 327.84 | -23.56 | no | 0.832 |
| closest approach to exit | 1571.72 ± 622.14 | 1595.17 ± 583.88 | +23.44 | no | 0.909 |
| died (rate) | 0.33 ± 0.47 | 0.28 ± 0.45 | -0.06 | yes | 1.000 |
| kills | 5.61 ± 3.04 | 6.17 ± 3.67 | +0.56 | yes | 0.664 |
| items picked up | 3.06 ± 2.25 | 3.67 ± 3.07 | +0.61 | yes | 0.554 |
| damage taken | 61.89 ± 35.36 | 64.94 ± 34.07 | +3.06 | no | 0.799 |
| health at end | 44.39 ± 34.56 | 44.72 ± 31.09 | +0.33 | yes | 0.979 |
| accuracy (hits/trigger pulls) | 0.61 ± 0.33 | 0.85 ± 0.42 | +0.24 | yes | 0.085 |
| shots with no enemy visible | 0.17 ± 0.37 | 0.00 ± 0.00 | -0.17 | yes | 0.229 |
| area explored (64u cells) | 84.94 ± 51.42 | 79.89 ± 49.21 | -5.06 | no | 0.769 |
| blocked moves | 5.89 ± 6.64 | 2.17 ± 3.11 | -3.72 | yes | 0.046 |
| actions used | 104.06 ± 30.51 | 100.06 ± 32.81 | -4.00 | — | 0.710 |

notional cost/episode: baseline $0.636, policy $0.761

### report-v3: E1M1

valid runs: baseline 6, policy 6 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 80.33 ± 166.15 | 30.33 ± 44.21 | -50.00 | no | 0.804 |
| closest approach to exit | 943.67 ± 166.15 | 993.67 ± 44.21 | +50.00 | no | 0.804 |
| died (rate) | 0.67 ± 0.47 | 0.50 ± 0.50 | -0.17 | yes | 1.000 |
| kills | 5.67 ± 1.60 | 5.17 ± 1.77 | -0.50 | no | 0.754 |
| items picked up | 5.17 ± 1.67 | 6.67 ± 2.69 | +1.50 | yes | 0.373 |
| damage taken | 87.17 ± 18.95 | 77.83 ± 33.18 | -9.33 | yes | 0.657 |
| health at end | 18.00 ± 19.84 | 34.33 ± 32.99 | +16.33 | yes | 0.424 |
| accuracy (hits/trigger pulls) | 0.60 ± 0.11 | 0.64 ± 0.11 | +0.05 | yes | 0.495 |
| shots with no enemy visible | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| area explored (64u cells) | 86.33 ± 62.31 | 85.50 ± 56.38 | -0.83 | no | 0.970 |
| blocked moves | 2.33 ± 1.80 | 1.33 ± 2.21 | -1.00 | yes | 0.524 |
| actions used | 76.50 ± 39.83 | 85.00 ± 36.21 | +8.50 | — | 0.678 |

notional cost/episode: baseline $0.465, policy $0.574

### report-v3: E1M2

valid runs: baseline 6, policy 6 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 283.50 ± 79.95 | 199.67 ± 143.09 | -83.83 | no | 0.242 |
| closest approach to exit | 1424.83 ± 80.29 | 1508.67 ± 142.81 | +83.83 | no | 0.242 |
| died (rate) | 0.17 ± 0.37 | 0.17 ± 0.37 | +0.00 | — | 1.000 |
| kills | 8.17 ± 1.77 | 9.00 ± 3.65 | +0.83 | yes | 0.654 |
| items picked up | 3.33 ± 1.25 | 3.00 ± 1.15 | -0.33 | no | 0.830 |
| damage taken | 62.33 ± 20.86 | 67.17 ± 22.80 | +4.83 | no | 0.714 |
| health at end | 47.33 ± 24.07 | 39.83 ± 24.68 | -7.50 | no | 0.631 |
| accuracy (hits/trigger pulls) | 0.91 ± 0.29 | 1.10 ± 0.59 | +0.19 | yes | 0.533 |
| shots with no enemy visible | 0.17 ± 0.37 | 0.00 ± 0.00 | -0.17 | yes | 1.000 |
| area explored (64u cells) | 125.67 ± 6.99 | 105.83 ± 35.75 | -19.83 | no | 0.317 |
| blocked moves | 1.50 ± 0.96 | 1.17 ± 1.34 | -0.33 | yes | 0.830 |
| actions used | 116.50 ± 7.83 | 105.83 ± 31.68 | -10.67 | — | 1.000 |

notional cost/episode: baseline $0.669, policy $0.778

### report-v3: E1M3

valid runs: baseline 6, policy 6 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 489.83 ± 332.66 | 553.00 ± 397.20 | +63.17 | yes | 0.799 |
| closest approach to exit | 2346.67 ± 332.49 | 2283.17 ± 397.20 | -63.50 | yes | 0.799 |
| died (rate) | 0.17 ± 0.37 | 0.17 ± 0.37 | +0.00 | — | 1.000 |
| kills | 3.00 ± 2.94 | 4.33 ± 3.40 | +1.33 | yes | 0.582 |
| items picked up | 0.67 ± 0.75 | 1.33 ± 2.21 | +0.67 | yes | 0.805 |
| damage taken | 36.17 ± 40.70 | 49.83 ± 38.24 | +13.67 | no | 0.589 |
| health at end | 67.83 ± 36.81 | 60.00 ± 28.95 | -7.83 | no | 0.712 |
| accuracy (hits/trigger pulls) | 0.33 ± 0.25 | 0.80 ± 0.22 | +0.46 | yes | 0.019 |
| shots with no enemy visible | 0.33 ± 0.47 | 0.00 ± 0.00 | -0.33 | yes | 0.453 |
| area explored (64u cells) | 42.83 ± 23.84 | 48.33 ± 33.26 | +5.50 | yes | 0.807 |
| blocked moves | 13.83 ± 5.76 | 4.00 ± 4.16 | -9.83 | yes | 0.015 |
| actions used | 119.17 ± 1.86 | 109.33 ± 23.85 | -9.83 | — | 1.000 |

notional cost/episode: baseline $0.773, policy $0.932
