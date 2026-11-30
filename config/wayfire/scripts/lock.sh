#!/usr/bin/env bash
set -u

CACHE_DIR="$HOME/.cache/wayfire-wallpaper"
WALL_LINK="$CACHE_DIR/current_wall"
mkdir -p "$CACHE_DIR"

# 1. Sync from wallpaper.sh cache if available
if [ -f "$CACHE_DIR/current" ] && [ -f "$(cat "$CACHE_DIR/current")" ]; then
    ln -sf "$(cat "$CACHE_DIR/current")" "$WALL_LINK"
# 2. Or query awww / swww directly for the active desktop wallpaper
elif command -v awww >/dev/null 2>&1; then
    LIVE="$(awww query 2>/dev/null | sed -n 's/.*image: //p' | head -n1)"
    [ -f "$LIVE" ] && ln -sf "$LIVE" "$WALL_LINK"
elif command -v swww >/dev/null 2>&1; then
    LIVE="$(swww query 2>/dev/null | sed -n 's/.*image: //p' | head -n1)"
    [ -f "$LIVE" ] && ln -sf "$LIVE" "$WALL_LINK"
fi

# 3. Ultimate fallback: snapshot live desktop if no wallpaper file found
if [ ! -f "$WALL_LINK" ] && command -v grim >/dev/null 2>&1; then
    grim "$WALL_LINK"
fi

if command -v hyprlock >/dev/null 2>&1; then
    pgrep -x hyprlock >/dev/null || exec hyprlock
else
    exec swaylock -f -c 141218
fi
