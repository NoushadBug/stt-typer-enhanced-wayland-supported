#!/bin/bash

# STT Typer Toggle Script
# Checks if the speech-to-text process is running and toggles it

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STT_TYPER="/home/noushadbug/.local/bin/stt-typer"
PID_FILE="/tmp/stt_typer.pid"

# Kill old Python process if running
if pgrep -f "stt-typer.*main.py" > /dev/null; then
    echo "Stopping old Python process..."
    pkill -f "stt-typer.*main.py"
    while pgrep -f "stt-typer.*main.py" > /dev/null; do
        sleep 1
    done
fi

# Kill old Rust tray if running
if pgrep -f "stt-typer-tray" > /dev/null; then
    echo "Stopping Rust tray..."
    pkill -f "stt-typer-tray"
    while pgrep -f "stt-typer-tray" > /dev/null; do
        sleep 1
    done
fi

rm -f "$PID_FILE"

# Start the Rust version with the tray
echo "Starting stt-typer (Rust version)..."
nohup "$STT_TYPER" --tray > /tmp/stt_typer.log 2>&1 &

echo $! > "$PID_FILE"
echo "stt-typer started with PID: $!"
