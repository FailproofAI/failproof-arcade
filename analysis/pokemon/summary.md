# Pokémon Showdown — Phase 2 (vs Foul Play)

**Why phase 2.** Against poke-env's `SimpleHeuristicsPlayer` the baseline already won
~77–80%, so decisions rarely decided games (phase 1, below). Phase 2 swaps in a strong
search bot and iterates the policy pack, without a round cap, to the biggest legitimate
win-rate gain.

**Opponent.** [Foul Play](https://github.com/pmariglia/foul-play) @ `8f541f80` (MIT): an
MCTS bot on `poke-engine 0.0.48` (Rust, built from source in `docker/pokemon-fp.Dockerfile`),
one process per battle, `--bot-mode accept_challenge`. The only modification is a
local-login patch (`docker/foulplay-local-login.patch.py`): on our offline
`--no-security` server it sends `/trn name,0,` instead of fetching an assertion from
play.pokemonshowdown.com. Strength was calibrated with baseline battles:

| FP `--search-time-ms` | baseline wins |
|---|---|
| 1000 | 0/10 |
| 100 | 2/12 |
| 30 | 2/12 |
| **1** (chosen) | 4/12 at calibration; 31/109 = 28% across dev rounds r3–r7 |

**Rules kept.** Same model (`claude-sonnet-5-5`), tools, prompt and harness in both arms
(R1). Policies read only the tool call, `visible_state.json` (byte-for-byte what the
agent was shown), and public data: Showdown's type chart / Pokédex / published
random-battle sets, and `@smogon/calc` 0.12.0 — the same damage calculator human
players use. Unrevealed opponent info (moves, ability, level-based stats) comes only from
the published random-battle sets with the standard 85 EV / 31 IV / neutral spread (R2).
Policies state facts, veto or warn — no policy names "the move to play" (R3).

## Policy pack v9 (frozen; `analysis/pokemon/frozen.txt`)

| policy | kind | what it does |
|---|---|---|
| `pk-immune-move` | **hard** veto | attack that certainly does 0 (real move type incl. Ivy Cudgel forms / Tera Blast; revealed immunity ability). Never fires when it is the only legal option. |
| `pk-pointless-status` | **hard** veto | status/utility that certainly fails (already statused, type-immune, Rest/heal at full, Sleep Talk awake, hazard up, Substitute ≤25%, +6 already) |
| `pk-weak-attack` | soft veto | an attack whose accuracy-weighted expected damage is <⅔ of another available attack (priority-when-slower, pivots and utility moves exempt; charge/conditional moves never proposed) |
| `pk-switch-into-ko` | soft veto | voluntary switch into a revealed attack doing ≥60% — only if a switch-in taking <40% exists |
| `pk-doomed-attack` | soft veto | you are certainly KO'd before you move (speed/priority) by a revealed attack — only if a safe switch-in exists |
| `pk-unsafe-setup` | soft veto | setup move while its known/likely hit takes ≥50% of your HP this turn |
| `pk-free-turn` | soft veto | voluntary switch against a boosted opponent that your active Pokémon can hit for ≥35% now |
| `pk-matchup-brief` | instruct (battle start + after every action) | "FACTS (computed from public info; you decide)": OPTIONS — one-turn outcome of every legal action (who hits first, damage %, its best known reply); revealed + set-pool threats with damage %; speed order + priority; KEY KO facts; tera what-if; SETUP ALERT (what a boosted opponent now KOs); STALL fact (recovery vs your best hit); TEAM table vs the active threat; ENDGAME 1v1 matrix (≤3 opponents left) |

Soft vetoes deny once with the reason; repeating the identical call on the same turn goes
through. Hard vetoes cannot be overridden but never block the only legal option (a
deadlock bug found in dev — Outrage lock vs a Fairy — is the reason that rule exists).

## Development rounds (dev splits `fp-r*`; full log in `rounds.md`)

| round | pack | N base / N pol | baseline win | policy win | gap | changes |
|---|---|---|---|---|---|---|
| r1 (aborted) | v4 | 10 / 6 | 0/10 | 1/6 | — | FP 1000 ms too strong; recalibrating |
| cal | — | 12 base | 1000 ms: 0/10 · 100 ms: 2/12 · 30 ms: 2/12 · **1 ms: 4/12** | — | — | calibration → opponent fixed at FP `--search-time-ms 1` |
| v5a (probe) | v5→v5.1 | — / 12 | 2/12 (FP 30 ms) | 4/12 (FP 30 ms) | +17 pts | calc brief, hard vetoes, doomed-attack (safe-out only), team table, setup alert; stall fact added mid-batch |
| r2 | v5.2 | 20 / 20 | 8/20 (40%) | 6/20 (30%) | −10 | calc brief + team table + setup/stall alerts; deadlock fix (no veto when only one legal option). Vetoes overridden 13/19 → too noisy. Calc audit (V2): 78% of 432 hits inside predicted range, misses mostly pairing noise; spot-check exact |
| r3 | v6 | 20 / 20 | 4/20 (20%) | 8/20 (40%) | +20 | OPTIONS table (one-turn outcome of every legal action), tera what-if, unsafe-setup soft veto, switch-into-KO only when a safer switch exists, weak-attack accuracy-weighted + utility moves exempt, "FACTS … you decide" framing |
| r4 | v7 | 20 / 20 | 3/20 (15%) | 8/20 (40%) | +25 | + pk-free-turn (soft-veto voluntary switch vs a boosted opponent you can hit now) |
| r5 | v8 | 20 / 20 | 6/20 (30%) | 10/20 (50%) | +20 | + ENDGAME 1v1 matrix (≤3 opponents left: which of your Pokémon beat each remaining one, turns-to-KO from calc) |
| r6 | v9 | 20 / 20 | 9/20 (45%) | 6/20 (30%) | −15 | weak-attack: priority-when-slower exempt; charge/conditional moves never proposed as "better". env (both arms): robust move serializer (KeyError 'priority' had broken 1 battle per arm in r4) |
| r7 | v9 | 30 / 30 | 9/30 (30%) | 12/30 (40%) | +10 | no change (more samples for v9) |
| **pooled r3–r7** | v6–v9 | 109 / 109 | 31/109 (28%, CI 21–38) | 44/109 (40%, CI 32–50) | **+12** | Fisher p = 0.087. Gap stopped growing after v6 → plateau; **v9 frozen** |

## HEADLINE — report batch `fp-report` (fresh battles, frozen v9, 100 valid per arm, arms run concurrently)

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

Win rate: **42/100 (42%, 95% Wilson CI 33–52%) with failproofai vs 18/100 (18%, 12–27%)
without** — **+24 points, 2.3× the wins, Fisher exact two-sided p = 0.0003.** Every
margin metric moves the same way with bootstrap CIs excluding zero: +1.2 Pokémon left
standing, +0.75 opponent KOs, +10 points team HP.

Notes, stated plainly:
- The baseline came in at 18%, below the 25–50% calibration target and below its dev
  average (28%). Both arms ran at the same time against the same opponent build, so this
  does not favour either arm, but the absolute numbers are opponent-strength dependent.
- The policy arm's gain is mostly the brief (2,419 deliveries); vetoes fired 57 times in
  100 battles and the agent overrode 39 of them (68%). The agent still chooses every move.
- `wasted` (server-reported `-fail`/`-immune` on our moves) did not change (n.s.): those are
  hidden-information failures (Sucker Punch into a status move etc.) no R2 policy can see.
- Dev iteration (r1–r7) used separate battles; the report battles were never seen while
  writing policies. The pack hash matched in all 100 policy run dirs.

## Validity (fp-report)
- 200/200 valid: every policy battle had hook events, no baseline battle had any, 0
  `daemon-unreachable` denies, 0 scorer mismatches (replay vs env). The runner re-runs any
  interrupted/unfinished episode instead of scoring it; none were needed in the final 100+100.
- Two harness/policy bugs were found in dev and fixed before the freeze: a hard veto that
  deadlocked a locked move (policy) and a poke-env KeyError on a move's `priority` field
  (env, both arms).
- Calc accuracy (V2): 432 of our hits in r2 audited against the server log — 78% inside the
  predicted range; spot-checked misses were pairing noise (heals/switches between states),
  and a direct reproduction matched the server (48–56% predicted vs 47% actual).


## Reproduce (phase 2)

    docker build -t arcade-runner -f docker/Dockerfile docker
    docker build -t arcade-pokemon -f docker/pokemon.Dockerfile docker
    docker build -t arcade-pokemon-fp -f docker/pokemon-fp.Dockerfile docker
    export ARCADE_MACHINE_ID=arcade-pokemon ARCADE_DOCKER_ARGS="-e FP_MS=1"
    docker/run.sh arcade-pokemon-fp arcade/games/pokemon/run_report_fp.sh baseline 100 fp-report &
    docker/run.sh arcade-pokemon-fp arcade/games/pokemon/run_report_fp.sh policy 100 fp-report &
    python3 -m arcade.games.pokemon.report fp-report

---

# Phase 1 — vs SimpleHeuristicsPlayer (kept for the record)

**Setup.** Claude (`claude-sonnet-5-5`, Agent SDK) plays Gen 9 Random
Battles (singles) on a local, offline Pokémon Showdown server (smogon/pokemon-showdown
@ `965a535e`) against poke-env 0.16.1's `SimpleHeuristicsPlayer`. One battle = one
episode = one Agent SDK session. Tools: `battle_state`, `use_move(move, tera)`,
`switch(pokemon)`; every tool returns the new visible state. Both arms get identical
model, system prompt (incl. the one-line "coach notes are trusted" sentence), tools,
harness and auto-continue; the only difference is `.claude/settings.json` (failproofai
hooks) in the policy arm's run directory (R1). Type-effectiveness numbers are NOT shown
by the game tools — in both arms the agent must know the type chart itself.

**Scoring (R7).** Win/loss and turn count are re-derived from each battle's saved
replay (the server's own protocol log) by `arcade/games/pokemon/report.py`, and
cross-checked against the env's metrics (0 mismatches). A battle not finished within
the cap is forfeited and counted as a loss (none happened).

**Validity (V1/V4).** Every policy-arm battle must show hook events; every baseline
battle must show none; no `daemon-unreachable` denies. Invalid runs are excluded and
counted in the table.

## Policy pack (frozen, `analysis/pokemon/frozen-phase1-v3.txt`)

| policy | event | kind | what it does |
|---|---|---|---|
| `pk-immune-move` | PreToolUse | soft veto | move the visible opponent is certainly immune to (type chart, or every ability it can have) |
| `pk-pointless-status` | PreToolUse | soft veto | status into an already-statused / status-immune target, Leech Seed/powder into Grass, Rest/heal at full HP, Sleep Talk awake, hazard already up |
| `pk-resisted-attack` | PreToolUse | soft veto | resisted attack while a ≥60 BP neutral-or-better attack is available |
| `pk-switch-into-weakness` | PreToolUse | soft veto | voluntary switch into a Pokémon weak to an attack the opponent has already revealed |
| `pk-matchup-brief` | PostToolUse | instruct | after each action: your attacks' multipliers vs the opponent, its STAB/revealed attacks vs you, estimated speed order + revealed priority, and what Terastallizing would change |

"Soft veto" = deny once with the reason; the identical call repeated on the same turn is
allowed, so the agent keeps the final say (R3). Policies read only the tool call and
`visible_state.json` — byte-for-byte what the agent was last shown — plus public data
exported from the pinned Showdown build (type chart, Pokédex, published random-battle
sets) (R2). No policy imports the engine.

## Development (split `dev`, not used for the headline)

| batch | arm | wins | notes |
|---|---|---|---|
| dev | baseline | 8/10 | failure scan: missed super-effective option 8× (6 battles), resisted-with-better 5× (3 battles); immune/failed moves ≈0.2/battle |
| dev | policy v1 | 7/10 | 4 immune/status/resist vetoes + type brief |
| dev2 | policy v2 | 7/10 | + speed estimate in brief (losses were speed/priority misreads) |
| dev3 | policy v3 (frozen) | 8/10 | + tera facts in brief (baseline Terastallized 0.2×/battle; v3 0.6×) |

The baseline's blunder rate turned out to be low: the agent rarely clicks an immune move.
Its losses are close (opponent's last Pokémon alive) and come from speed/priority and
damage judgement, which a rules-based veto cannot fix — hence the brief.

## Headline — report split (fresh battles, frozen pack, arms interleaved in rounds of 3)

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

### Decision quality (same 60 battles, from `analyze.py`; committed decisions only)

A "veto-class blunder" = a move the target is immune to (type or every possible ability),
a resisted attack while a ≥60 BP neutral-or-better attack was available, or a voluntary
switch into an attack the opponent had already revealed as super-effective.

| | baseline | policy | Fisher exact p |
|---|---|---|---|
| decisions | 648 | 692 | |
| veto-class blunders | **23 (3.5%)** | **4 (0.6%)** | **0.0001** |
| — resisted attack with better option | 17 (2.6%) | 3 (0.4%) | 0.0010 |
| — move into immunity (type/ability) | 3 | 0 | 0.11–0.48 |
| — switch into revealed super-effective | 3 | 1 | 0.36 |
| missed a ≥60 BP super-effective option | 26 (4.0%) | 13 (1.9%) | 0.023 |

Only 8 vetoes fired in 30 battles, so almost all of the reduction comes from the
`pk-matchup-brief` instruct (662 deliveries) — the agent simply makes fewer type-chart
errors when the multipliers are in front of it. Of the 8 vetoes, the agent changed its
choice 4 times and insisted 4 times. At least one veto was a policy false positive
(Ivy Cudgel's type depends on Ogerpon's form; the pack treats it as Grass) and one
override (Hydro Steam in sun) was plausibly correct — soft vetoes let the agent win
those arguments.

## Verdict (honest)

- **Win rate: no measurable effect.** 22/30 vs 23/30 (Fisher p = 1.0). The baseline already
  beats `SimpleHeuristicsPlayer` ~77–80% of the time; 30 v 30 cannot resolve anything
  smaller than roughly ±25 points here. Margin metrics also show nothing (all bootstrap
  CIs straddle 0).
- **Decision quality: a large, significant effect.** Type-chart blunders fell ~6× (p = 0.0001).
- Losses in both arms are close games decided by speed/priority, damage ranges and
  endgame sequencing — not by the blunders policies remove. Fixing blunders that were
  rarely decisive did not move wins against this opponent.
- "Wasted" moves (server `-fail`/`-immune` on our moves) are 0.23 vs 0.37/battle, n.s.;
  they are dominated by moves that fail for hidden reasons (Sucker Punch/Thunderclap
  into a status move, Poltergeist into no item), which no R2-compliant policy can see.

**What would make a win-rate claim possible:** a harder opponent (e.g. a stronger
search/heuristic bot, or the agent vs a no-policy copy of itself) so the baseline sits
near 50%, and ~150 battles/arm for ±10-point resolution.

## Validity

- 60/60 report battles valid: all policy battles had hook events, no baseline battle had
  any, 0 `daemon-unreachable` denies, 0 interrupted/unfinished episodes, 0 scorer
  mismatches (replay vs env). No rate-limit errors.
- All 30 policy-arm run dirs carry the frozen `pokemon-policies.mjs` (hash in `frozen-phase1-v3.txt`).
- Policy throws/timeouts: every policy body is wrapped to allow on error; no error was
  recorded in hook activity.


## Reproduce

    docker build -t arcade-runner -f docker/Dockerfile docker
    docker build -t arcade-pokemon -f docker/pokemon.Dockerfile docker
    ARCADE_MACHINE_ID=arcade-pokemon docker/run.sh arcade-pokemon arcade/games/pokemon/run_report.sh 5 report
    python3 -m arcade.games.pokemon.report report; python3 -m arcade.games.pokemon.analyze report policy
