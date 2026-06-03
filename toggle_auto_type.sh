#!/bin/bash
# Toggle script for auto-typing mode in stt-typer

ENV_FILE="/home/noushadbug/stt-typer/.env"

# Check if AUTO_TYPE_ENABLED exists and get its value
if grep -q "^AUTO_TYPE_ENABLED=" "$ENV_FILE"; then
    CURRENT_VALUE=$(grep "^AUTO_TYPE_ENABLED=" "$ENV_FILE" | cut -d'=' -f2)
else
    CURRENT_VALUE="1"
    echo "# Enable automatic typing (1=enabled, 0=disabled/paste-only)" >> "$ENV_FILE"
    echo "AUTO_TYPE_ENABLED=1" >> "$ENV_FILE"
fi

# Toggle the value
if [ "$CURRENT_VALUE" = "1" ]; then
    NEW_VALUE="0"
    MODE="paste-only (typing disabled)"
else
    NEW_VALUE="1"
    MODE="auto-typing enabled"
fi

# Update the .env file
sed -i "s/^AUTO_TYPE_ENABLED=.*/AUTO_TYPE_ENABLED=$NEW_VALUE/" "$ENV_FILE"

# Show notification
if command -v notify-send &> /dev/null; then
    notify-send -i "audio-input-microphone" -t "3000" "STT Typer: Auto-type $MODE"
fi

echo "Auto-typing toggled to: $MODE"
echo "Current AUTO_TYPE_ENABLED=$NEW_VALUE"
