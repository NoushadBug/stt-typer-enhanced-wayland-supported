#!/bin/bash

# STT Typer Toggle Script
# Checks if the speech-to-text process is running and toggles it

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="/tmp/stt_typer.pid"
LOG_FILE="/tmp/stt_typer.log"

# Use pgrep to find the running process. We look for 'uv run main.py' or just 'main.py'
if pgrep -f "uv run main.py" > /dev/null || pgrep -f "python.*main.py" > /dev/null; then
    echo "STT Typer is running. Stopping gracefully..."
    # Send SIGINT to allow graceful cleanup and transcription
    pkill -INT -f "uv run main.py" || pkill -INT -f "python.*main.py"

    # Wait for the process to exit
    MAX_WAIT=10
    COUNT=0
    while (pgrep -f "uv run main.py" > /dev/null || pgrep -f "python.*main.py" > /dev/null) && [ $COUNT -lt $MAX_WAIT ]; do
        sleep 1
        COUNT=$((COUNT+1))
    done

    # Force kill if still running
    if pgrep -f "uv run main.py" > /dev/null || pgrep -f "python.*main.py" > /dev/null; then
        pkill -KILL -f "uv run main.py" || pkill -KILL -f "python.*main.py"
    fi

    rm -f "$PID_FILE"
    # Note: Notification is handled by main.py upon exit, but we can add one here for certainty
else
    # Language mode detection from flag file
    FLAG_FILE="/tmp/stt_typer_bengali.flag"
    if [ -f "$FLAG_FILE" ]; then
        MODE="bengali"
        export BENGALI_MODE=1
    else
        MODE="english"
        export BENGALI_MODE=0
    fi
    
    cd "$SCRIPT_DIR"
    # Run in background
    nohup uv run main.py > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    # Notification is handled by main.py upon start
fi
