# unciv-bridge (failproof-arcade)

Patch against [Unciv](https://github.com/yairm210/Unciv) (MPL-2.0, see LICENSE) at the commit in `UPSTREAM_COMMIT`
(4.22.19). Unciv is used unmodified as a game engine and client, except for:

- `core/.../arcade/ArcadeBridge.kt` (new): headless game, one Human civ driven over a localhost JSON-lines socket;
  exposes only what that civ's player can see in the normal UI (own empire, visible tiles/units/cities, the game's own
  battle-preview numbers and city-site suggestion). All other civs are the stock Unciv AI.
- `desktop/.../ArcadeLauncher.kt` (new): entry point for the bridge.

- `UnitActions.kt`: two GUI calls guarded so unit actions can be listed without a world screen (headless).
- `SpecificUnitAutomation.kt`: the "City within distance" exception (thrown by stock AI settler automation, which aborted the whole turn for every civ) becomes a plain return.
- `TurnManager.kt`: an exception in one automated unit's turn-start action no longer aborts the whole turn
  (hit when the agent automated a settler: `SpecificUnitAutomation` throws "City within distance").

Build: `./build.sh` (needs docker; downloads Gradle and dependencies).
- `SoundPlayer.kt`: a sound lookup without the client file layer returns "no sound" instead of throwing (headless engine; a PlaySound trigger crashed one report game mid-turn, and a startup race crashed others).
