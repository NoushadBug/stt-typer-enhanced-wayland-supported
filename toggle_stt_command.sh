#!/bin/bash
# STT Voice Command Mode Toggle Script
# Toggles between starting and stopping the voice command mode

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="/tmp/stt_command.pid"
LOG_FILE="/tmp/stt_command.log"

start_command() {
    cd "$SCRIPT_DIR"

    # Check if already running
    if [ -f "$PID_FILE" ]; then
        OLD_PID=$(cat "$PID_FILE")
        if ps -p $OLD_PID > /dev/null 2>&1; then
            echo "❌ Voice command mode already running (PID: $OLD_PID)"
            echo "Run again to stop it."
            return 1
        else
            # Stale PID file, remove it
            rm -f "$PID_FILE"
        fi
    fi

    echo "Starting voice command mode..."
    echo "Logs: $LOG_FILE"

    # Start process and save PID
    uv run commands/main.py >> "$LOG_FILE" 2>&1 &
    CHILD_PID=$!

    # Wait a moment for PID to be written and process to start
    sleep 0.5

    # Verify process is running before saving PID
    if ps -p $CHILD_PID > /dev/null 2>&1; then
        echo $CHILD_PID > "$PID_FILE"
        echo "Voice command mode started (PID: $CHILD_PID)"
    else
        echo "❌ Failed to start voice command mode"
        return 1
    fi

    return 0
}

stop_command() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        echo "Stopping voice command mode (PID: $PID)..."
        if ps -p $PID > /dev/null 2>&1; then
            # Try graceful shutdown first
            kill -TERM $PID 2>/dev/null
            # Wait up to 3 seconds for graceful shutdown
            for i in {1..30}; do
                if ! ps -p $PID > /dev/null 2>&1; then
                    break
                fi
                sleep 0.1
            done

            # Force kill if still running
            if ps -p $PID > /dev/null 2>&1; then
                kill -KILL $PID 2>/dev/null
                sleep 0.5
            fi
        fi

        rm -f "$PID_FILE"
        echo "Voice command mode stopped"
        return 0
    else
        echo "Voice command mode not running"
        return 1
    fi
}

# Toggle based on current state
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p $PID > /dev/null 2>&1; then
        stop_command
    else
        # Stale PID file or process died, clean up and start fresh
        rm -f "$PID_FILE"
        echo "🔄 Cleaning up stale state and starting..."
        start_command
    fi
else
    start_command
fi
