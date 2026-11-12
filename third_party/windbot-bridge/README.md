# windbot-bridge (AGPL-3.0-or-later)

A small patch to [WindBot Ignite](https://github.com/ProjectIgnis/windbot) (pinned at
`UPSTREAM_COMMIT`) so that one WindBot seat asks an external process — our Claude
agent's game environment — for every decision instead of its scripted executor.

- `LlmBridge.cs` — new file: serialises the decision request plus the duel state this
  seat can see (WindBot's Duel model, built only from what the server sends this
  player) as newline JSON over `WINDBOT_BRIDGE=host:port`, reads back the choice.
- `windbot.patch` — sends the DeckLimits block Multirole expects in CREATE_GAME (stock WindBot omits it and is rejected as a version mismatch), hooks the decision methods in `GameAI.cs`, emits win/turn/replay
  events from `GameBehavior.cs`, saves the server-sent replay to `WINDBOT_REPLAY_DIR`.

The opponent is stock, unpatched WindBot. Like upstream, this code is AGPL-3.0;
see `LICENSE`. The rest of failproof-arcade does not link against it — it talks to
the bot over a socket.
