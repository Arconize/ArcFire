#!/usr/bin/env bash
set -u

CACHE_DIR="$HOME/.cache/wayfire-wallpaper"
CURRENT_FILE="$CACHE_DIR/current"
AUTO_PID_FILE="$CACHE_DIR/auto.pid"

json_escape() {
    printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

case "${1:-wallpaper}" in
    wallpaper)
        name="None"
        if [ -f "$CURRENT_FILE" ]; then
            name="$(basename "$(cat "$CURRENT_FILE")")"
            name="${name%.*}"
            # Truncate long filenames cleanly
            [ "${#name}" -gt 18 ] && name="${name:0:15}..."
        fi

        if [ -f "$AUTO_PID_FILE" ] && kill -0 "$(cat "$AUTO_PID_FILE")" 2>/dev/null; then
            icon="󰑖"
            mode="Auto-cycle ON"
            class="auto"
        else
            icon="󰸉"
            mode="Manual"
            class="manual"
        fi

        text="$(json_escape "$icon  $name")"
        tooltip="$(json_escape "Wallpaper: $name ($mode)\nLeft-click: Next\nRight-click: Pick\nMiddle-click: Toggle Auto-Cycle")"
        printf '{"text":"%s","tooltip":"%s","class":"%s"}\n' "$text" "$tooltip" "$class"
        ;;
    utils)
        printf '{"text":"󰀻  Utils","tooltip":"Left-click: Workspace Hub\\nRight-click: App Launcher\\nMiddle-click: System Monitor","class":"utils"}\n'
        ;;
esac
