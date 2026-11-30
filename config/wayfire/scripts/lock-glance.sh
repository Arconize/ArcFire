#!/usr/bin/env bash
set -u

case "${1:-glance}" in
    glance)
        DATE="$(date +'%a, %d %b')"
        WEATHER="$(python3 -c '
import json, os
p = os.path.expanduser("~/.cache/eww-weather.json")
d = json.load(open(p))
print(f"{d[\"icon\"]} {d[\"temp\"]}")
' 2>/dev/null || true)"
        [ -n "$WEATHER" ] && echo "$DATE  ·  $WEATHER" || echo "$DATE"
        ;;
    battery)
        BAT_DIR="$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -n1)"
        if [ -n "$BAT_DIR" ]; then
            CAP="$(cat "$BAT_DIR/capacity" 2>/dev/null || echo "")"
            STAT="$(cat "$BAT_DIR/status" 2>/dev/null || echo "")"
            ICON="󰁹"
            [ "$STAT" = "Charging" ] && ICON="󰂄"
            echo "$ICON ${CAP}%"
        fi
        ;;
esac
