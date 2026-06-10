#!/usr/bin/env bash
# stt-typer get-last-output - Copy last transcription to clipboard

LAST_OUTPUT_FILE="${XDG_CACHE_HOME:-$HOME/.cache}/stt-typer/last-output.txt"

if [ ! -f "$LAST_OUTPUT_FILE" ]; then
    echo "Error: No previous transcription found."
    echo "File: $LAST_OUTPUT_FILE"
    exit 1
fi

LAST_OUTPUT=$(cat "$LAST_OUTPUT_FILE")

if [ -z "$LAST_OUTPUT" ]; then
    echo "Error: Last transcription is empty."
    exit 1
fi

# Try Wayland clipboard first
if command -v wl-copy &> /dev/null; then
    echo "$LAST_OUTPUT" | wl-copy
    echo "✓ Copied to clipboard (wl-copy)"
    exit 0
fi

# Fallback to X11
if command -v xclip &> /dev/null; then
    echo "$LAST_OUTPUT" | xclip -selection clipboard
    echo "✓ Copied to clipboard (xclip)"
    exit 0
fi

echo "Error: No clipboard tool found. Install wl-copy (Wayland) or xclip (X11)"
exit 1
