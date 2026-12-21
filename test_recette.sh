#!/bin/bash
echo "=== TEST RECETTE KOKOYCOM STUDIO ==="
for s in rtl_tcp rigctld-r8500 wf-stream dec-worker mumble-hq rx-agent; do
  printf "%-16s : %s\n" "$s" "$(systemctl is-active $s)"
done
echo "API Status       : $(curl -s -m 2 http://localhost:8090/api/status)"
echo "Test Audio 800Hz : $(curl -s -m 2 'http://localhost:8090/api/sound?test=test_st')"
