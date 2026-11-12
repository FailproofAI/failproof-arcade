# pokerth-bridge

`pokerth.patch` applies to the PokerTH 1.1.2 Debian bookworm source (`apt-get source pokerth`, Debian patches
applied). Licence: AGPL-3+ (same as PokerTH; see the upstream COPYING). What it adds, all inactive unless the
env vars are set:
- `ARCADE_BRIDGE=host:port` — auto-start a local game; at each human decision send the human-visible state
  as JSON and play the reply through the normal GUI action functions (`gui/qt/gametable/arcadebridge.h`).
- `ARCADE_DECK_SEED`, `ARCADE_SWAP=1` — deterministic deck per hand / swapped hole cards + button (duplicate play).
Built by `docker/poker.Dockerfile`. `third_party/pokerth-src/` is only a local working copy — do not commit it.
