#!/usr/bin/env bash
cd "$(dirname "$0")"
pkill -f "node bot.js" 2>/dev/null
sleep 2
rm -f sessions/session/Singleton*
nohup node bot.js > bot_output.log 2>&1 &
echo "PID: $!"
