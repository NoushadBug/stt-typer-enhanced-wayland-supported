#!/bin/bash
# STT Voice Command Mode Toggle Script
# Toggles between starting and stopping the voice command mode

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="/tmp/stt_command.pid"
LOG_FILE="/tmp/stt_command.log"

start_command() {
    cd "$SCRIPT_DIR"
    echo "Starting voice command mode..."
    echo "Logs: $LOG_FILE"
    uv run commands/main.py >> "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    echo "Voice command mode started (PID: $(cat $PID_FILE))"
}

stop_command() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        if ps -p $PID > /dev/null 2>&1; then
            echo "Stopping voice command mode (PID: $PID)..."
            kill $PID
            rm "$PID_FILE"
            echo "Voice command mode stopped"
        else
            echo "Voice command mode not running"
            rm -f "$PID_FILE"
        fi
    else
        echo "Voice command mode not running"
    fi
}

# Toggle based on current state
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p $PID > /dev/null 2>&1; then
        stop_command
    else
        start_command
    fi
else
    start_command
fi
