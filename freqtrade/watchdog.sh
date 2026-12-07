#!/bin/bash
# Restarts Freqtrade DRY-RUN instances if the process dies or its log is >15 min stale.
# Does not touch . or any live-trading process.
ROOT=.
cd "$ROOT"
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate" 2>/dev/null || true
LOG="$ROOT/user_data/logs/watchdog.log"
mkdir -p "$ROOT/user_data/logs" "$ROOT/user_data/run"

check_one() {
  local name="$1" config="$2" log="$3"
  local pidfile="$ROOT/user_data/run/${name}.pid"
  local pid=""
  [ -f "$pidfile" ] && pid=$(cat "$pidfile")
  local age=999999
  if [ -f "$log" ]; then
    age=$(( $(date +%s) - $(stat -c %Y "$log") ))
  fi
  local alive=0
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    alive=1
  fi
  if [ "$alive" -eq 0 ] || [ "$age" -gt 900 ]; then
    echo "$(date '+%F %T %Z') restart $name: pid=${pid:-none} log_age=${age}s" >> "$LOG"
    if [ -n "$pid" ] && [ "$alive" -eq 1 ]; then
      kill "$pid" 2>/dev/null || true
      sleep 3
    fi
    nohup freqtrade trade --config "$config" --userdir "$ROOT/user_data" --logfile "$log" \
      >> "$ROOT/user_data/logs/${name}.out" 2>&1 &
    echo $! > "$pidfile"
  fi
}

while true; do
  sleep 120
  [ -f "$ROOT/user_data/run/meanrev.pid" ] || [ -f "$ROOT/user_data/run/meanrev.wanted" ] && \
    check_one meanrev "$ROOT/config_meanrev.json" "$ROOT/user_data/logs/meanrev.log"
  [ -f "$ROOT/user_data/run/reldisc.pid" ] || [ -f "$ROOT/user_data/run/reldisc.wanted" ] && \
    check_one reldisc "$ROOT/config_reldisc.json" "$ROOT/user_data/logs/reldisc.log"
done
