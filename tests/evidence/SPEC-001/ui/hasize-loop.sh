#!/usr/bin/env bash
# usage: hasize_loop.sh URL SESSION RUNS  -> prints per-run count of hasSize assertions in console
URL=$1; S="-s=$2"; RUNS=${3:-3}
playwright-cli $S open "$URL" >/dev/null 2>&1
for i in $(seq 1 $RUNS); do
  [ $i -gt 1 ] && playwright-cli $S reload >/dev/null 2>&1
  for t in $(seq 1 15); do sleep 2; g=$(playwright-cli $S eval "() => !!document.querySelector('flt-glass-pane')" 2>&1 | grep -c true); [ "$g" = 1 ] && break; done
  sleep 4
  out=$(playwright-cli $S console 2>&1)
  echo "run $i: glass=$g hasSize=$(echo "$out" | grep -c 'hasSize') didChangeViewFocus=$(echo "$out" | grep -c 'didChangeViewFocus') errors=$(echo "$out" | grep -o 'Errors: [0-9]*' | head -1)"
done
playwright-cli $S close >/dev/null 2>&1
