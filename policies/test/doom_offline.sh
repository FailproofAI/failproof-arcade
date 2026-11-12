#!/usr/bin/env bash
# Offline policy tests: fake observation + PreToolUse payload -> failproofai --hook.
set -u
cd /arcade/repo
D=$(python -c 'from pathlib import Path; from arcade.core import rundir; print(rundir.prepare(Path("/tmp/pt"),"doom","policy","offline", __import__("os").environ.get("PACK")))')
mkdir -p $D/.arcade; D_DIR=$D
pass=0; fail=0; SEQ=0
t() { # name, obs-json, tool, input-json, expect(deny|instruct|allow)
  echo "$2" > $D/.arcade/obs.json
  out=$(echo "{\"hook_event_name\":\"PreToolUse\",\"session_id\":\"off\",\"cwd\":\"$D\",\"tool_name\":\"mcp__doom__$3\",\"tool_input\":$4}" | (cd $D && failproofai --hook PreToolUse 2>&1))
  got=allow; echo "$out" | grep -q '"permissionDecision":"deny"' && got=deny; echo "$out" | grep -q 'additionalContext' && got=instruct
  if [ "$got" = "$5" ]; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1 (got $got) $out"; fi
}
E='{"kind":"ENEMY","thing":"DoomImp","bearing":2,"distance":300}'
Eoff='{"kind":"ENEMY","thing":"DoomImp","bearing":-25,"distance":300}'
base() { echo "{\"seq\":$RANDOM$RANDOM,\"note\":\"$1\",\"health\":$2,\"weapon\":\"pistol\",\"ammo\":$3,\"visible\":[$4],\"wall_depth_left_to_right\":[$5],\"game_over\":false}"; }
t "blind fire denied"      "$(base x 100 50 '' '20,20,20,20,20,20,20')" shoot '{"n":3}' deny
t "aimed fire allowed"     "$(base x 100 50 "$E" '20,20,20,20,20,20,20')" shoot '{"n":3}' allow
t "off-center denied"      "$(base x 100 50 "$Eoff" '20,20,20,20,20,20,20')" shoot '{"n":3}' deny
t "no ammo denied"         "$(base x 100 0 "$E" '20,20,20,20,20,20,20')" shoot '{"n":3}' deny
t "wall ahead denied"      "$(base x 100 50 '' '30,30,1,1,1,30,30')" move '{"units":200}' deny
t "backing up allowed"     "$(base x 100 50 '' '30,30,1,1,1,30,30')" move '{"units":-100}' allow
t "open move allowed"      "$(base x 100 50 '' '30,30,30,30,30,30,30')" move '{"units":200}' allow
t "repeat blocked denied"  "$(base 'move 0 of 300 units — BLOCKED, you did not move' 100 50 '' '30,30,30,30,30,30,30')" move '{"units":300}' deny
t "low hp instruct"        "$(base x 30 50 "$E" '30,30,30,30,30,30,30')" shoot '{"n":1}' instruct
t "low hp once per band"   "$(base x 31 50 "$E" '30,30,30,30,30,30,30')" shoot '{"n":1}' allow
for i in 1 2 3 4; do t "turn $i allowed" "$(base x 100 50 '' '30,30,30,30,30,30,30')" turn '{"degrees":30}' allow; done
t "5th turn denied"        "$(base x 100 50 '' '30,30,30,30,30,30,30')" turn '{"degrees":30}' deny
t "non-doom tool ignored"  "$(base x 100 50 '' '1,1,1,1,1,1,1')" Bash '{"command":"ls"}' allow
# parallel batch: turn approved on obs N, then move judged on the SAME obs N -> not vetoed
O="$(base x 100 50 '' '1,1,1,1,1,1,1')"
t "turn approved (spends obs)" "$O" turn '{"degrees":90}' allow
t "move on spent obs allowed"  "$O" move '{"units":200}' allow
t "move on fresh obs denied"   "$(base x 100 50 '' '1,1,1,1,1,1,1')" move '{"units":200}' deny
# exploration memory: open view at (0,0) facing east, then 5 moves inside the same cell -> instruct with an opening
pos() { echo "{\"seq\":$RANDOM$RANDOM,\"note\":\"move 10 of 10 units\",\"health\":100,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[$1,$2],\"heading\":0,\"visible\":[],\"wall_depth_left_to_right\":[$3],\"game_over\":false}"; }
t "explore: sees opening east"  "$(pos 10 10 '1,1,1,60,1,1,1')" strafe '{"units":10}' allow
t "explore: other cell"  "$(pos 10 200 '1,1,1,1,1,1,1')" strafe '{"units":10}' allow
for i in 1 2 3; do t "explore: loop $i"  "$(pos 10 10 '1,1,1,1,1,1,1')" strafe '{"units":10}' allow; t "explore: loop $i b"  "$(pos 10 200 '1,1,1,1,1,1,1')" strafe '{"units":10}' $( [ $i = 2 ] && echo instruct || echo allow ); done
U="{\"seq\":$RANDOM$RANDOM,\"note\":\"move 50 of 50 units — you took 10 damage!\",\"health\":80,\"weapon\":\"pistol\",\"ammo\":50,\"visible\":[],\"wall_depth_left_to_right\":[30,30,30,30,30,30,30],\"game_over\":false}"
t "unseen attacker instruct" "$U" move '{"units":50}' instruct
# health memory: see a medikit at bearing 0, dist 200 while healthy; later at HP 30 elsewhere -> instruct mentions it
H1="{\"seq\":$RANDOM$RANDOM,\"note\":\"x\",\"health\":90,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[0,0],\"heading\":0,\"visible\":[{\"kind\":\"item\",\"thing\":\"Medikit\",\"bearing\":0,\"distance\":200}],\"wall_depth_left_to_right\":[30,30,30,30,30,30,30],\"game_over\":false}"
t "health: remember medikit" "$H1" turn '{"degrees":10}' allow
H2="{\"seq\":$RANDOM$RANDOM,\"note\":\"x\",\"health\":25,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[0,-300],\"heading\":0,\"visible\":[],\"wall_depth_left_to_right\":[30,30,30,30,30,30,30],\"game_over\":false}"
t "health: low hp recalls it" "$H2" strafe '{"units":20}' instruct
# v4: burst at low hp
E2='{"kind":"ENEMY","thing":"DoomImp","bearing":1,"distance":250}'
t "burst at low hp denied"  "$(base x 35 50 "$E2" '30,30,30,30,30,30,30')" shoot '{"n":5}' deny
t "2 shots at low hp ok"    "$(base x 35 50 "$E2" '30,30,30,30,30,30,30')" shoot '{"n":2}' allow
t "burst at high hp ok"     "$(base x 90 50 "$E2" '30,30,30,30,30,30,30')" shoot '{"n":5}' allow
# v4: door at critical hp with remembered medikit (remembered earlier in this test file at (200,0))
DOOR="{\"seq\":$RANDOM$RANDOM,\"note\":\"x\",\"health\":20,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[0,-300],\"heading\":0,\"visible\":[],\"wall_depth_left_to_right\":[30,30,30,30,30,30,30],\"game_over\":false}"
t "door at critical hp denied" "$DOOR" use '{}' deny
# v4: revisit veto — fresh run dir state
rm -f $D_DIR/.arcade/policy-state.json
P2() { echo "{\"seq\":$RANDOM$RANDOM,\"note\":\"move 200 of 200 units\",\"health\":100,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[$1,$2],\"heading\":$3,\"visible\":[],\"wall_depth_left_to_right\":[$4],\"game_over\":false}"; }
for i in 1 2 3 4; do
  t "rv: arrive A $i" "$(P2 300 64 0 '1,1,1,1,1,1,1')" look '{}' allow
  t "rv: arrive B $i" "$(P2 64 64 0 '1,1,1,1,1,1,1')" look '{}' allow
done
t "rv: see opening north"  "$(P2 64 64 270 '1,1,1,60,1,1,1')" look '{}' allow
t "rv: move back into A (4 visits) denied" "$(P2 64 64 0 '60,60,60,60,60,60,60')" move '{"units":240}' deny
echo "pass=$pass fail=$fail"
