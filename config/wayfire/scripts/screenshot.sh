#!/usr/bin/env bash
set -u

OUT_DIR="$HOME/Pictures/Screenshots"
mkdir -p "$OUT_DIR"
FILE="$OUT_DIR/$(date +%Y-%m-%d_%H-%M-%S).png"

case "${1:-region}" in
    region)
        GEOM="$(slurp)" || exit 0
        grim -g "$GEOM" - | tee "$FILE" | wl-copy
        ;;
    full)
        grim - | tee "$FILE" | wl-copy
        ;;
esac

notify-send "Screenshot Saved" "Copied to clipboard & saved to $(basename "$FILE")"
