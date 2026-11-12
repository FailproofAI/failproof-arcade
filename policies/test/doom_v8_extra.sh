#!/usr/bin/env bash
# v8 checks: one instruct per observation, calm-only notes, caps; vetoes-only pack has no instructs.
cd /arcade/repo
pass=0; fail=0
run() { # pack name obs tool input expect
  echo "$3" > $D/.arcade/obs.json
  out=$(echo "{\"hook_event_name\":\"PreToolUse\",\"session_id\":\"v8\",\"cwd\":\"$D\",\"tool_name\":\"mcp__doom__$4\",\"tool_input\":$5}" | (cd $D && failproofai --hook PreToolUse 2>&1))
  got=allow; echo "$out" | grep -q '"permissionDecision":"deny"' && got=deny; echo "$out" | grep -q 'additionalContext' && got=instruct
  if [ "$got" = "$6" ]; then pass=$((pass+1)); echo "ok   [$1] $2"; else fail=$((fail+1)); echo "FAIL [$1] $2 (got $got) $out"; fi; }
O() { echo "{\"seq\":$1,\"note\":\"x\",\"health\":$2,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[0,0],\"heading\":0,\"visible\":[$3],\"wall_depth_left_to_right\":[30,30,30,30,30,30,30],\"game_over\":false}"; }
E='{"kind":"ENEMY","thing":"DoomImp","bearing":1,"distance":250}'
for pack in doom-v8 doom-v8-vetoes; do
  D=$(python -c "from pathlib import Path; from arcade.core import rundir; print(rundir.prepare(Path('/tmp/pt'),'doom','policy','$pack-x','$pack'))"); mkdir -p $D/.arcade
  if [ $pack = doom-v8 ]; then
    run $pack "low hp, enemy on screen: no note"   "$(O 1 30 "$E")" turn '{"degrees":5}' allow
    run $pack "low hp, calm: note"                 "$(O 2 30 '')"   turn '{"degrees":5}' instruct
    run $pack "same observation: no 2nd note"      "$(O 2 30 '')"   move '{"units":50}' allow
    run $pack "blind fire still vetoed"            "$(O 3 90 '')"   shoot '{"n":1}' deny
    run $pack "burst at low hp vetoed"             "$(O 4 35 "$E")" shoot '{"n":5}' deny
  else
    run $pack "low hp, calm: NO note"              "$(O 2 30 '')"   turn '{"degrees":5}' allow
    run $pack "blind fire vetoed"                  "$(O 3 90 '')"   shoot '{"n":1}' deny
    run $pack "off-center vetoed"                  "$(O 4 90 '{"kind":"ENEMY","thing":"DoomImp","bearing":-25,"distance":300}')" shoot '{"n":1}' deny
    run $pack "burst at low hp vetoed"             "$(O 5 35 "$E")" shoot '{"n":5}' deny
  fi
done
echo "pass=$pass fail=$fail"
