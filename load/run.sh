#!/bin/bash
# Usage: bash load/run.sh "RATE REPEAT" ...   Needs the stand-in AI (start.ps1 -StandIn).
TMPK="${TEMP:-/tmp}"; cd "$(dirname "$0")/.."
for pair in "$@"; do set -- $pair
  sleep 8
  MSYS_NO_PATHCONV=1 docker run --rm -i --network pramaan_default -e RATE=$1 -e REPEAT=$2 -e TIME=${TIME:-30s} grafana/k6 run --quiet --summary-export=/dev/stderr - < load/ask.js 2>$TMPK/k6.json >$TMPK/k6.txt
  python - "$1" "$2" <<'PY'
import re, sys
t = open("/tmp/k6.txt" if not sys.platform.startswith("win") else __import__("os").environ["TEMP"] + "/k6.txt", encoding="utf-8", errors="replace").read()
g = lambda k: (re.search(rf"{k}\.*:\s*(.+)", t) or [0, "none"])[1].strip()
print(f"{sys.argv[1]}/s, {float(sys.argv[2]):.0%} repeats | done {g('http_reqs')} | failed {g('http_req_failed')} | saved {g('saved_answers')} | links {g('links_instead_of_answer')}\n    all  {g('http_req_duration')}\n    saved {g('ms_saved')}\n    new   {g('ms_new')}\n    dropped {g('dropped_iterations')}")
PY
done
