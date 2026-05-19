#!/bin/bash

# STT Typer Language Toggle Script
# Toggles between English and Bengali modes

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FLAG_FILE="/tmp/stt_typer_bengali.flag"
LOG_FILE="/tmp/stt_typer.log"

if [ -f "$FLAG_FILE" ]; then
    # Currently in Bengali mode, switch to English
    rm -f "$FLAG_FILE"
    NEW_MODE="English"
    export BENGALI_MODE=0
else
    # Currently in English mode, switch to Bengali
    touch "$FLAG_FILE"
    NEW_MODE="Bengali"
    export BENGALI_MODE=1
fi

# Notify user of language change
notify-send -t 1000 -h "string:transient:1" "STT Typer" "Language switched to $NEW_MODE"
# Play sound feedback
canberra-gtk-play -i message-new-instant 2>/dev/null || true

# If STT Typer is running, restart it to apply changes
if pgrep -f "uv run main.py" > /dev/null || pgrep -f "python.*main.py" > /dev/null; then
    echo "Restarting STT Typer to apply language change..."
    "$SCRIPT_DIR/toggle_stt.sh" # Stop
    sleep 1
    "$SCRIPT_DIR/toggle_stt.sh" # Start
fi
