
### report300: all maps

valid runs: baseline 30, policy 30 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.03 ± 0.18 | 0.03 ± 0.18 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 479.53 ± 250.37 | 482.03 ± 272.62 | +2.50 | yes | 0.971 |
| closest approach to exit | 1376.87 ± 691.42 | 1374.13 ± 735.89 | -2.73 | yes | 0.987 |
| died (rate) | 0.43 ± 0.50 | 0.53 ± 0.50 | +0.10 | no | 0.600 |
| kills | 7.47 ± 3.36 | 7.87 ± 3.81 | +0.40 | yes | 0.701 |
| items picked up | 7.67 ± 6.51 | 7.13 ± 6.29 | -0.53 | no | 0.768 |
| damage taken | 91.50 ± 33.01 | 95.97 ± 34.54 | +4.47 | no | 0.619 |
| health at end | 30.07 ± 32.15 | 25.27 ± 30.80 | -4.80 | no | 0.566 |
| accuracy (hits/trigger pulls) | 0.88 ± 0.40 | 0.93 ± 0.51 | +0.05 | yes | 0.666 |
| shots with no enemy visible | 0.87 ± 1.63 | 0.00 ± 0.00 | -0.87 | yes | 0.000 |
| area explored (64u cells) | 175.77 ± 102.27 | 166.23 ± 100.40 | -9.53 | no | 0.723 |
| blocked moves | 12.30 ± 8.89 | 8.73 ± 4.93 | -3.57 | yes | 0.060 |
| actions used | 229.90 ± 85.50 | 215.80 ± 83.19 | -14.10 | — | 0.525 |

notional cost/episode: baseline $5.104, policy $5.413

### report300 — paired by (map, seed): 30 pairs

| metric | mean Δ (policy − baseline) | pairs better / worse / tie | p (sign-flip) |
|---|---|---|---|
| exit reached (rate) | +0.00 | 1 / 1 / 28 | 1.000 |
| progress toward exit (map units) | +2.50 | 13 / 14 / 3 | 0.949 |
| closest approach to exit | -2.73 | 13 / 14 / 3 | 0.939 |
| died (rate) | +0.10 | 2 / 5 / 23 | 0.448 |
| kills | +0.40 | 9 / 11 / 10 | 0.595 |
| items picked up | -0.53 | 11 / 14 / 5 | 0.506 |
| damage taken | +4.47 | 15 / 14 / 1 | 0.535 |
| health at end | -4.80 | 14 / 14 / 2 | 0.538 |
| accuracy (hits/trigger pulls) | +0.05 | 15 / 14 / 1 | 0.604 |
| shots with no enemy visible | -0.87 | 11 / 0 / 19 | 0.001 |
| area explored (64u cells) | -9.53 | 9 / 21 / 0 | 0.406 |
| blocked moves | -3.57 | 17 / 10 / 3 | 0.081 |

### report300: E1M1

valid runs: baseline 10, policy 10 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.10 ± 0.30 | 0.10 ± 0.30 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 481.90 ± 304.81 | 535.20 ± 353.11 | +53.30 | yes | 0.730 |
| closest approach to exit | 542.30 ± 304.71 | 488.80 ± 353.11 | -53.50 | yes | 0.729 |
| died (rate) | 0.10 ± 0.30 | 0.40 ± 0.49 | +0.30 | no | 0.301 |
| kills | 9.00 ± 2.05 | 8.70 ± 1.95 | -0.30 | no | 0.835 |
| items picked up | 15.70 ± 3.69 | 15.00 ± 2.97 | -0.70 | no | 0.707 |
| damage taken | 110.30 ± 18.66 | 123.90 ± 17.40 | +13.60 | no | 0.129 |
| health at end | 33.80 ± 23.53 | 24.50 ± 24.13 | -9.30 | no | 0.425 |
| accuracy (hits/trigger pulls) | 0.84 ± 0.28 | 0.89 ± 0.21 | +0.05 | yes | 0.656 |
| shots with no enemy visible | 0.90 ± 2.07 | 0.00 ± 0.00 | -0.90 | yes | 0.209 |
| area explored (64u cells) | 289.90 ± 55.40 | 270.70 ± 58.93 | -19.20 | no | 0.484 |
| blocked moves | 12.50 ± 6.10 | 8.50 ± 4.88 | -4.00 | yes | 0.154 |
| actions used | 274.90 ± 50.62 | 261.10 ± 47.17 | -13.80 | — | 0.544 |

notional cost/episode: baseline $4.853, policy $7.132

### report300: E1M2

valid runs: baseline 10, policy 10 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 285.50 ± 96.90 | 275.40 ± 97.66 | -10.10 | no | 0.706 |
| closest approach to exit | 1422.80 ± 96.83 | 1432.70 ± 97.59 | +9.90 | no | 0.710 |
| died (rate) | 0.20 ± 0.40 | 0.30 ± 0.46 | +0.10 | no | 1.000 |
| kills | 9.40 ± 3.38 | 11.00 ± 3.63 | +1.60 | yes | 0.385 |
| items picked up | 5.60 ± 2.84 | 5.20 ± 2.82 | -0.40 | no | 0.825 |
| damage taken | 59.60 ± 37.00 | 73.60 ± 37.30 | +14.00 | no | 0.426 |
| health at end | 50.60 ± 38.89 | 36.60 ± 36.34 | -14.00 | no | 0.431 |
| accuracy (hits/trigger pulls) | 1.04 ± 0.44 | 1.24 ± 0.70 | +0.20 | yes | 0.466 |
| shots with no enemy visible | 0.90 ± 1.45 | 0.00 ± 0.00 | -0.90 | yes | 0.034 |
| area explored (64u cells) | 172.60 ± 53.47 | 172.20 ± 57.65 | -0.40 | no | 0.991 |
| blocked moves | 7.10 ± 4.28 | 7.30 ± 4.84 | +0.20 | no | 0.965 |
| actions used | 249.70 ± 100.84 | 235.40 ± 93.45 | -14.30 | — | 0.829 |

notional cost/episode: baseline $9.028, policy $7.898

### report300: E1M3

valid runs: baseline 10, policy 10 (invalid: baseline 0, policy 0)

| metric | baseline mean ± sd | policy mean ± sd | Δ | better? | p (perm.) |
|---|---|---|---|---|---|
| exit reached (rate) | 0.00 ± 0.00 | 0.00 ± 0.00 | +0.00 | — | 1.000 |
| progress toward exit (map units) | 671.20 ± 106.59 | 635.50 ± 140.25 | -35.70 | no | 0.546 |
| closest approach to exit | 2165.50 ± 106.86 | 2200.90 ± 139.98 | +35.40 | no | 0.546 |
| died (rate) | 1.00 ± 0.00 | 0.90 ± 0.30 | -0.10 | yes | 1.000 |
| kills | 4.00 ± 0.45 | 3.90 ± 0.54 | -0.10 | no | 1.000 |
| items picked up | 1.70 ± 1.10 | 1.20 ± 0.98 | -0.50 | no | 0.428 |
| damage taken | 104.60 ± 2.97 | 90.40 ± 23.95 | -14.20 | yes | 0.004 |
| health at end | 5.80 ± 3.19 | 14.70 ± 26.50 | +8.90 | yes | 0.505 |
| accuracy (hits/trigger pulls) | 0.75 ± 0.39 | 0.65 ± 0.27 | -0.10 | no | 0.551 |
| shots with no enemy visible | 0.80 ± 1.25 | 0.00 ± 0.00 | -0.80 | yes | 0.210 |
| area explored (64u cells) | 64.80 ± 9.96 | 55.80 ± 17.31 | -9.00 | no | 0.207 |
| blocked moves | 17.30 ± 11.38 | 10.40 ± 4.57 | -6.90 | yes | 0.099 |
| actions used | 165.10 ± 50.83 | 150.90 ± 56.18 | -14.20 | — | 0.590 |

notional cost/episode: baseline $1.433, policy $1.210
