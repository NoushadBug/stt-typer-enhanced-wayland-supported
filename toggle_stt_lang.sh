#!/bin/bash

# STT Typer Language Toggle Script
# Toggles between English and Bengali mode

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env"
FLAG_FILE="/tmp/stt_typer_bengali.flag"

# 1. Determine current mode
BENGALI_MODE=0
if [ -f "$ENV_FILE" ]; then
    if grep -q "BENGALI_MODE=1" "$ENV_FILE"; then
        BENGALI_MODE=1
    fi
fi
if [ -f "$FLAG_FILE" ]; then
    BENGALI_MODE=1
fi

# 2. Toggle mode
if [ "$BENGALI_MODE" -eq 1 ]; then
    # Switch to English
    if [ -f "$ENV_FILE" ]; then
        sed -i 's/BENGALI_MODE=1/BENGALI_MODE=0/' "$ENV_FILE"
    fi
    rm -f "$FLAG_FILE"
    notify-send -t 1000 "STT Typer" "Switched to English Mode"
    echo "Switched to English mode"
else
    # Switch to Bengali
    if [ -f "$ENV_FILE" ]; then
        if grep -q "BENGALI_MODE=" "$ENV_FILE"; then
            sed -i 's/BENGALI_MODE=0/BENGALI_MODE=1/' "$ENV_FILE"
        else
            echo "BENGALI_MODE=1" >> "$ENV_FILE"
        fi
    else
        echo "BENGALI_MODE=1" > "$ENV_FILE"
    fi
    touch "$FLAG_FILE"
    notify-send -t 1000 "STT Typer" "Switched to Bengali Mode"
    echo "Switched to Bengali mode"
fi

# 3. Restart app if it's running
if pgrep -f "main.py" > /dev/null; then
    echo "Restarting STT Typer..."
    "$SCRIPT_DIR/toggle_stt.sh" # Stop
    sleep 1
    "$SCRIPT_DIR/toggle_stt.sh" # Start
fi
