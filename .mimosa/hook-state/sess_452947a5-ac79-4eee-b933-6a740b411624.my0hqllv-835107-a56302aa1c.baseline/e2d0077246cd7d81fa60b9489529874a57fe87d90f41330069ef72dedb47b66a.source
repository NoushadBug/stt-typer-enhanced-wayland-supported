#!/bin/bash

# STT Typer Retry Last Transcription
#
# Used by the tray's "Retry last transcription" menu item: re-runs the STT
# pipeline (transcribe + type) on the recording that was kept when the
# previous session's transcription failed (rate limit, API outage, ...).
# No new audio is recorded - main.py --retry loads the kept wav.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_FILE="/tmp/stt_typer.log"

# A live session owns the microphone and the state file; never run both.
if pgrep -f "stt-typer.*main.py" > /dev/null; then
    echo "STT Typer is already running - retry cancelled."
    exit 1
fi

cd "$SCRIPT_DIR"
nohup uv run main.py --retry >> "$LOG_FILE" 2>&1 &
echo "STT Typer retry started. PID: $!"
