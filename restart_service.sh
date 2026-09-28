#!/bin/bash

# STT Typer Full Service Restart
#
# Used by the tray's "Restart Service" menu item: stops any running STT
# session (graceful, then hard kill if it is hung), clears stale runtime
# files so nothing reads a dead session's state, and starts a fresh
# session in the current language mode.  The tray daemon re-execs itself
# right after launching this script, so the whole stack comes back clean.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="/tmp/stt_typer.pid"
FLAG_FILE="/tmp/stt_typer_bengali.flag"
LOG_FILE="/tmp/stt_typer.log"
# Keep in sync with stt_tray/state.py (XDG_RUNTIME_DIR preferred, /tmp fallback)
STATE_FILE="${XDG_RUNTIME_DIR:-/tmp}/stt_typer_state.json"

# 1. Stop the running service; hard-kill only if it ignores SIGTERM.
if pgrep -f "stt-typer.*main.py" > /dev/null; then
    echo "Stopping STT Typer..."
    pkill -f "stt-typer.*main.py"
    for _ in $(seq 1 10); do
        pgrep -f "stt-typer.*main.py" > /dev/null || break
        sleep 0.5
    done
    pkill -9 -f "stt-typer.*main.py" 2>/dev/null
    sleep 0.5
fi

# 2. Clear stale runtime files from the old session.
rm -f "$PID_FILE" "$STATE_FILE"

# 3. Start a fresh session in the current language mode.
if [ -f "$FLAG_FILE" ]; then
    BENGALI_MODE=1
else
    BENGALI_MODE=0
fi

cd "$SCRIPT_DIR"
nohup env BENGALI_MODE=$BENGALI_MODE uv run main.py > "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"

echo "STT Typer service restarted (BENGALI_MODE=$BENGALI_MODE). PID: $(cat "$PID_FILE")"
