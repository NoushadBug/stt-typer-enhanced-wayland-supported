#!/bin/bash
# Toggle STT Typer application

# Find the PIDs of the main.py process (more specific pattern)
PIDS=$(pgrep -f "uv run python main.py" || true)

if [ -n "$PIDS" ]; then
    echo "Stopping STT Typer..."
    echo "$PIDS" | xargs kill -SIGTERM
else
    echo "Starting STT Typer..."
    # Get the directory of the script
    DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
    cd "$DIR"

    # Run in background using uv
    nohup uv run python main.py > /tmp/stt_typer.stdout.log 2> /tmp/stt_typer.stderr.log &
fi
