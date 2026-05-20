#!/bin/bash
# Toggle STT Typer application

# Find the PID of the main.py process
PID=$(pgrep -f "python.*main.py")

if [ -n "$PID" ]; then
    echo "Stopping STT Typer (PID: $PID)..."
    kill -SIGTERM "$PID"
else
    echo "Starting STT Typer..."
    # Get the directory of the script
    DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
    cd "$DIR"
    
    # Run in background using uv
    uv run python main.py > /tmp/stt_typer.stdout.log 2> /tmp/stt_typer.stderr.log &
fi
