#!/bin/bash
# Restarts the main PAPER loop if its state file stops updating for >10 min (hung socket) or the process dies.
cd .
source .venv/bin/activate 2>/dev/null || source venv/bin/activate
while true; do
  sleep 120
  age=$(( $(date +%s) - $(stat -c %Y bot/state/state_paper.json) ))
  pid=$(pgrep -f "python bot/run_bot.py" | head -1)
  if [ -z "$pid" ] || [ "$age" -gt 600 ]; then
    echo "$(date '+%F %T') restart: pid=${pid:-none} state_age=${age}s" >> bot/logs/watchdog.log
    [ -n "$pid" ] && kill "$pid" && sleep 3
    nohup python bot/run_bot.py >> bot/logs/paper_loop.out 2>&1 &
  fi
done
