#!/bin/bash
# Stop Freqtrade dry-run instances only (does not touch .).
set -u
ROOT=.
which="${1:-both}"
stop_one() {
  local name="$1"
  local pidfile="$ROOT/user_data/run/${name}.pid"
  if [ -f "$pidfile" ]; then
    pid=$(cat "$pidfile")
    if kill -0 "$pid" 2>/dev/null; then
      echo "stopping $name pid=$pid"
      kill "$pid" || true
      for i in 1 2 3 4 5; do
        kill -0 "$pid" 2>/dev/null || break
        sleep 1
      done
      if kill -0 "$pid" 2>/dev/null; then
        echo "pid $pid still alive, sending TERM again"
        kill "$pid" || true
      fi
    else
      echo "$name pid $pid not running"
    fi
    rm -f "$pidfile"
  else
    echo "no pidfile for $name"
  fi
}
if [ "$which" = "meanrev" ] || [ "$which" = "both" ]; then
  stop_one meanrev
fi
if [ "$which" = "reldisc" ] || [ "$which" = "both" ]; then
  stop_one reldisc
fi
# Also stop this folder's watchdog if present (never the trading bot watchdog).
if [ -f "$ROOT/user_data/run/watchdog.pid" ]; then
  wpid=$(cat "$ROOT/user_data/run/watchdog.pid")
  if kill -0 "$wpid" 2>/dev/null; then
    echo "stopping freqtrade watchdog pid=$wpid"
    kill "$wpid" || true
  fi
  rm -f "$ROOT/user_data/run/watchdog.pid"
fi
