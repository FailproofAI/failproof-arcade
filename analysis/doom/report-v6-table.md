
### report-v6: all maps

valid runs: baseline 30, policy 30 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 252.17 ± 290.78 | 229.10 ± 248.25 | -23.07 | no | 0.753 |
| closest approach to exit | 1604.07 ± 606.18 | 1627.10 ± 587.84 | +23.03 | no | 0.884 |
| died (rate) | 0.23 ± 0.42 | 0.43 ± 0.50 | +0.20 | no | 0.174 |
| kills | 5.80 ± 2.96 | 5.10 ± 2.74 | -0.70 | no | 0.372 |
| items picked up | 4.23 ± 3.69 | 4.03 ± 3.49 | -0.20 | no | 0.858 |
| damage taken | 57.83 ± 35.85 | 65.47 ± 38.92 | +7.63 | no | 0.442 |
| health at end | 48.80 ± 34.50 | 39.67 ± 38.67 | -9.13 | no | 0.346 |
| accuracy (hits/trigger pulls) | 0.62 ± 0.20 | 0.64 ± 0.17 | +0.02 | yes | 0.671 |
| shots with no enemy visible | 0.80 ± 1.87 | 0.00 ± 0.00 | -0.80 | yes | 0.025 |
| area explored (64u cells) | 97.33 ± 53.74 | 82.10 ± 49.74 | -15.23 | no | 0.265 |
| blocked moves | 6.57 ± 7.03 | 4.63 ± 3.65 | -1.93 | yes | 0.205 |
| actions used | 110.07 ± 20.39 | 101.50 ± 30.22 | -8.57 | — | 0.219 |

notional cost/episode: baseline $0.741, policy $0.745

### report-v6 — paired by (map, seed): 30 pairs

| metric | mean Δ (policy − baseline) | pairs better / worse / tie | p (sign-flip) |
|---|---|---|---|
| exit reached (rate) | +0.00 | 0 / 0 / 30 | 1.000 |
| progress toward exit (map units) | -23.07 | 13 / 14 / 3 | 0.637 |
| closest approach to exit | +23.03 | 13 / 14 / 3 | 0.643 |
| died (rate) | +0.20 | 3 / 9 / 18 | 0.147 |
| kills | -0.70 | 8 / 17 / 5 | 0.204 |
| items picked up | -0.20 | 10 / 11 / 9 | 0.702 |
| damage taken | +7.63 | 9 / 21 / 0 | 0.293 |
| health at end | -9.13 | 10 / 20 / 0 | 0.224 |
| accuracy (hits/trigger pulls) | +0.01 | 13 / 11 / 1 | 0.917 |
| shots with no enemy visible | -0.80 | 6 / 0 / 24 | 0.033 |
| area explored (64u cells) | -15.23 | 14 / 16 / 0 | 0.140 |
| blocked moves | -1.93 | 15 / 12 / 3 | 0.067 |

### report-v6: E1M1

valid runs: baseline 10, policy 10 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 64.50 ± 108.16 | 24.60 ± 18.86 | -39.90 | no | 0.359 |
| closest approach to exit | 959.60 ± 107.87 | 999.40 ± 18.86 | +39.80 | no | 0.359 |
| died (rate) | 0.20 ± 0.40 | 0.60 ± 0.49 | +0.40 | no | 0.168 |
| kills | 6.60 ± 0.66 | 5.50 ± 0.67 | -1.10 | no | 0.005 |
| items picked up | 8.80 ± 2.09 | 7.50 ± 3.01 | -1.30 | no | 0.339 |
| damage taken | 83.70 ± 15.38 | 94.60 ± 14.59 | +10.90 | no | 0.143 |
| health at end | 25.10 ± 15.69 | 12.90 ± 14.52 | -12.20 | no | 0.108 |
| accuracy (hits/trigger pulls) | 0.65 ± 0.09 | 0.60 ± 0.09 | -0.05 | no | 0.298 |
| shots with no enemy visible | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| area explored (64u cells) | 149.00 ± 33.73 | 108.10 ± 53.96 | -40.90 | no | 0.073 |
| blocked moves | 2.70 ± 1.90 | 2.80 ± 2.71 | +0.10 | no | 1.000 |
| actions used | 113.00 ± 14.84 | 98.40 ± 31.94 | -14.60 | — | 0.252 |

notional cost/episode: baseline $0.764, policy $0.791

### report-v6: E1M2

valid runs: baseline 10, policy 10 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 187.60 ± 138.77 | 192.90 ± 155.41 | +5.30 | yes | 0.917 |
| closest approach to exit | 1520.80 ± 138.47 | 1515.50 ± 155.07 | -5.30 | yes | 0.917 |
| died (rate) | 0.40 ± 0.49 | 0.50 ± 0.50 | +0.10 | no | 1.000 |
| kills | 8.00 ± 2.45 | 7.30 ± 2.57 | -0.70 | no | 0.613 |
| items picked up | 2.90 ± 1.64 | 3.60 ± 2.24 | +0.70 | yes | 0.518 |
| damage taken | 57.90 ± 32.20 | 70.70 ± 29.87 | +12.80 | no | 0.389 |
| health at end | 45.80 ± 34.71 | 34.60 ± 34.22 | -11.20 | no | 0.503 |
| accuracy (hits/trigger pulls) | 0.70 ± 0.17 | 0.68 ± 0.21 | -0.01 | no | 0.885 |
| shots with no enemy visible | 1.10 ± 1.64 | 0.00 ± 0.00 | -1.10 | yes | 0.085 |
| area explored (64u cells) | 103.30 ± 33.74 | 98.80 ± 38.06 | -4.50 | no | 0.793 |
| blocked moves | 1.90 ± 1.04 | 2.60 ± 2.06 | +0.70 | no | 0.443 |
| actions used | 99.80 ± 28.26 | 92.30 ± 35.22 | -7.50 | — | 0.632 |

notional cost/episode: baseline $0.649, policy $0.522

### report-v6: E1M3

valid runs: baseline 10, policy 10 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 504.40 ± 345.97 | 469.80 ± 243.53 | -34.60 | no | 0.825 |
| closest approach to exit | 2331.80 ± 345.97 | 2366.40 ± 243.39 | +34.60 | no | 0.825 |
| died (rate) | 0.10 ± 0.30 | 0.20 ± 0.40 | +0.10 | no | 1.000 |
| kills | 2.80 ± 2.32 | 2.50 ± 1.91 | -0.30 | no | 0.860 |
| items picked up | 1.00 ± 0.89 | 1.00 ± 1.00 | +0.00 | — | 1.000 |
| damage taken | 31.90 ± 35.23 | 31.10 ± 37.17 | -0.80 | yes | 0.972 |
| health at end | 75.50 ± 28.91 | 71.50 ± 36.71 | -4.00 | no | 0.819 |
| accuracy (hits/trigger pulls) | 0.49 ± 0.27 | 0.64 ± 0.16 | +0.15 | yes | 0.244 |
| shots with no enemy visible | 1.30 ± 2.61 | 0.00 ± 0.00 | -1.30 | yes | 0.472 |
| area explored (64u cells) | 39.70 ± 19.01 | 39.40 ± 16.84 | -0.30 | no | 0.978 |
| blocked moves | 15.10 ± 5.82 | 8.50 ± 2.42 | -6.60 | yes | 0.008 |
| actions used | 117.40 ± 7.80 | 113.80 ± 15.29 | -3.60 | — | 0.742 |

notional cost/episode: baseline $0.810, policy $0.921
