#!/usr/bin/env bash
# Offline policy test (v4). Run inside arcade-pokemon-fp with --entrypoint bash.
set -euo pipefail
cd /arcade/repo
D=$(python3 -c "from pathlib import Path;from arcade.core import rundir;print(rundir.prepare(Path('/tmp/pt'),'pokemon','policy','t1',pack=__import__('os').environ.get('PACK')))")
cd "$D"
cat > visible_state.json <<'J'
{"turn":5,"finished":false,"your_decision_needed":true,"must_switch":false,"weather":[],"fields":[],"your_side":[],"opponent_side":[],"can_terastallize":true,
 "your_active":{"species":"garchomp","types":["dragon","ground"],"hp":"120/300","status":null,"level":74,"item":"choiceband","ability":"roughskin","tera_type":"steel","stats":{"hp":300,"atk":220,"def":180,"spa":150,"spd":160,"spe":190},"moves":["earthquake","dragonclaw","stoneedge","swordsdance"]},
 "opponent_active":{"species":"weavile","types":["dark","ice"],"hp":"90%","status":null,"level":79,"boosts":{"atk":2},"revealed_moves":["iceshard","tripleaxel"]},
 "your_team":[{"species":"garchomp","types":["dragon","ground"],"hp":"120/300","level":74,"active":true,"moves":["earthquake","stoneedge"],"stats":{"hp":300,"atk":220,"def":180,"spa":150,"spd":160,"spe":190}},
              {"species":"corviknight","types":["flying","steel"],"hp":"320/320","level":82,"active":false,"moves":["bravebird","bodypress"],"stats":{"hp":320,"atk":180,"def":230,"spa":120,"spd":190,"spe":150}},
              {"species":"tornadus","types":["flying"],"hp":"250/250","level":82,"active":false,"stats":{"hp":250,"atk":180,"def":150,"spa":220,"spd":160,"spe":230}}],
 "available_moves":[{"id":"earthquake","type":"ground","category":"physical","base_power":100},{"id":"dragonclaw","type":"dragon","category":"physical","base_power":80},{"id":"stoneedge","type":"rock","category":"physical","base_power":100},{"id":"swordsdance","type":"normal","category":"status","base_power":0}],
 "available_switches":["corviknight","tornadus"],"opponent_revealed_team":[{"species":"weavile","types":["dark","ice"],"hp":"90%","level":79,"revealed_moves":["iceshard","tripleaxel"],"boosts":{"atk":2}},{"species":"clefable","types":["fairy"],"hp":"60%","level":83,"revealed_moves":["moonblast"]},{"species":"gengar","fainted":true,"hp":"0%"},{"species":"zapdos","fainted":true,"hp":"0%"},{"species":"heatran","fainted":true,"hp":"0%"}]}
J
p() { echo "{\"hook_event_name\":\"$1\",\"session_id\":\"pt\",\"cwd\":\"$D\",\"tool_name\":\"mcp__pokemon__$2\",\"tool_input\":$3,\"tool_response\":{},\"prompt\":\"x\"}" | failproofai --hook "$1" 2>&1 | head -c 3000; echo; }
echo "-- dragonclaw (weak vs SE stoneedge?):"; p PreToolUse use_move '{"move":"dragonclaw"}'
echo "-- earthquake (doomed?):"; p PreToolUse use_move '{"move":"earthquake"}'
echo "-- switch tornadus into tripleaxel:"; p PreToolUse switch '{"pokemon":"tornadus"}'
echo "-- brief:"; p PostToolUse use_move '{"move":"stoneedge"}'
echo "-- prompt brief:"; p UserPromptSubmit x '{}'
