#!/usr/bin/env bash
# v6-specific checks (run with PACK=doom-v6): grounded repeat-blocked, no depth-based wall veto.
cd /arcade/repo
D=$(python -c 'from pathlib import Path; from arcade.core import rundir; print(rundir.prepare(Path("/tmp/pt"),"doom","policy","v6x","doom-v6"))'); mkdir -p $D/.arcade
pass=0; fail=0
t() { echo "$2" > $D/.arcade/obs.json
  out=$(echo "{\"hook_event_name\":\"PreToolUse\",\"session_id\":\"v6\",\"cwd\":\"$D\",\"tool_name\":\"mcp__doom__$3\",\"tool_input\":$4}" | (cd $D && failproofai --hook PreToolUse 2>&1))
  got=allow; echo "$out" | grep -q '"permissionDecision":"deny"' && got=deny; echo "$out" | grep -q 'additionalContext' && got=instruct
  if [ "$got" = "$5" ]; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1 (got $got) $out"; fi; }
O() { echo "{\"seq\":$RANDOM$RANDOM,\"note\":\"$1\",\"health\":100,\"weapon\":\"pistol\",\"ammo\":50,\"position\":[$2,$3],\"heading\":$4,\"visible\":[],\"wall_depth_left_to_right\":[1,1,1,1,1,1,1],\"game_over\":false}"; }
t "depth says wall, no veto"         "$(O 'turned +10°' 0 0 0)"   move '{"units":200}' allow
t "after BLOCKED, same move denied"  "$(O 'move 0 of 200 units — BLOCKED, you did not move' 0 0 0)" move '{"units":200}' deny
t "turned 30°: allowed"              "$(O 'turned +30°' 0 0 30)"  move '{"units":200}' allow
t "backwards from same spot allowed" "$(O 'turned -30°' 0 0 0)"   move '{"units":-100}' allow
t "same spot+heading again: denied"  "$(O 'turned -30°' 3 2 4)"   move '{"units":100}' deny
t "moved away: allowed"              "$(O 'strafe 64 of 64 units' 0 64 0)" move '{"units":100}' allow
echo "pass=$pass fail=$fail"
