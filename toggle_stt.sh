#!/bin/bash

# STT Typer Toggle Script
# Checks if the speech-to-text process is running and toggles it

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRAY_BINARY="/home/noushadbug/stt-typer/rust/app/src-tauri/target/release/stt-typer-tray"
PID_FILE="/tmp/stt_typer.pid"

# Kill old Python process if running
echo "Checking for old processes..."
if pgrep -f "stt-typer.*main.py" > /dev/null; then
    echo "Stopping old Python process..."
    pkill -9 -f "stt-typer.*main.py"
    while pgrep -f "stt-typer.*main.py" > /dev/null; do
        sleep 0.5
    done
    echo "Python process stopped"
fi

# Kill old Rust tray if running
if pgrep -f "stt-typer-tray" > /dev/null; then
    echo "Stopping old Rust tray..."
    pkill -9 -f "stt-typer-tray"
    while pgrep -f "stt-typer-tray" > /dev/null; do
        sleep 0.5
    done
    echo "Rust tray stopped"
fi

rm -f "$PID_FILE"

# Start the Rust tray
if [ -f "$TRAY_BINARY" ]; then
    echo "Starting stt-typer tray..."
    cd "$SCRIPT_DIR"
    nohup "$TRAY_BINARY" > /tmp/stt_typer.log 2>&1 &

    echo $! > "$PID_FILE"
    echo "✓ stt-typer tray started successfully (PID: $!)"

    # Wait a bit and verify it's running
    sleep 2
    if pgrep -f "stt-typer-tray" > /dev/null; then
        echo "✓ Tray is running"
    else
        echo "✗ Warning: Tray may not have started, check logs:"
        tail -20 /tmp/stt_typer.log
    fi
else
    echo "✗ Error: Tray binary not found at $TRAY_BINARY"
    exit 1
fi
