#!/bin/bash

# STT Typer Toggle Script
# Checks if the speech-to-text process is running and toggles it

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="/tmp/stt_typer.pid"
LOG_FILE="/tmp/stt_typer.log"

if pgrep -f "uv run main.py" > /dev/null || pgrep -f "python.*main.py" > /dev/null; then
    echo "STT Typer is running. Stopping gracefully..."
    # Send SIGINT to allow for graceful cleanup (typing current transcription)
    pkill -INT -f "main.py"

    # Wait for process to exit
    MAX_WAIT=5
    COUNT=0
    while (pgrep -f "main.py" > /dev/null) && [ $COUNT -lt $MAX_WAIT ]; do
        sleep 1
        COUNT=$((COUNT+1))
    done

    # Force kill if it didn't stop
    if pgrep -f "main.py" > /dev/null; then
        pkill -KILL -f "main.py"
    fi

    rm -f "$PID_FILE"
else
    # Check language mode from .env or flag file
    # Priority: .env file
    BENGALI_MODE=0
    if [ -f "$SCRIPT_DIR/.env" ]; then
        if grep -q "BENGALI_MODE=1" "$SCRIPT_DIR/.env"; then
            BENGALI_MODE=1
        fi
    fi

    # Also check flag file for backward compatibility/easy toggle
    FLAG_FILE="/tmp/stt_typer_bengali.flag"
    if [ -f "$FLAG_FILE" ]; then
        BENGALI_MODE=1
    fi

    MODE_TEXT="english"
    if [ "$BENGALI_MODE" -eq 1 ]; then
        MODE_TEXT="bengali"
    fi
    
    cd "$SCRIPT_DIR"
    # Ensure dependencies are synced and run
    nohup uv run main.py > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    echo "STT Typer started in $MODE_TEXT mode. PID: $(cat $PID_FILE)"
fi
