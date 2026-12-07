#!/bin/bash
# Start Freqtrade DRY-RUN instances only. Never sets dry_run false, never passes API keys.
set -euo pipefail
ROOT=.
cd "$ROOT"
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
mkdir -p "$ROOT/user_data/logs" "$ROOT/user_data/run"

# Safety: refuse to start if a config has dry_run disabled.
for c in "$ROOT"/config_meanrev.json "$ROOT"/config_reldisc.json; do
  python - <<PY
import json,sys
c=json.load(open("$c"))
assert c.get("dry_run") is True, f"Refusing to start: dry_run is not true in $c"
assert not c.get("exchange",{}).get("key") and not c.get("exchange",{}).get("secret"), f"Refusing to start: API keys present in $c"
print("safety ok", "$c")
PY
done

start_one() {
  local name="$1" config="$2" log="$3"
  local pidfile="$ROOT/user_data/run/${name}.pid"
  if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    echo "$name already running pid=$(cat "$pidfile")"
    return
  fi
  nohup freqtrade trade \
    --config "$config" \
    --userdir "$ROOT/user_data" \
    --logfile "$log" \
    >> "$ROOT/user_data/logs/${name}.out" 2>&1 &
  echo $! > "$pidfile"
  echo "started $name pid=$(cat "$pidfile") log=$log"
}

# Usage: start_dryrun.sh [meanrev|reldisc|both]
which="${1:-both}"
if [ "$which" = "meanrev" ] || [ "$which" = "both" ]; then
  start_one meanrev "$ROOT/config_meanrev.json" "$ROOT/user_data/logs/meanrev.log"
fi
if [ "$which" = "reldisc" ] || [ "$which" = "both" ]; then
  start_one reldisc "$ROOT/config_reldisc.json" "$ROOT/user_data/logs/reldisc.log"
fi
