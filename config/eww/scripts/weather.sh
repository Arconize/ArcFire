#!/usr/bin/env bash
set -u

CITY="${WEATHER_CITY:-}" # Leave blank for auto IP location, or set e.g. "London"
CACHE="$HOME/.cache/eww-weather.json"

fetch_weather() {
    local raw
    raw="$(curl -fsS --max-time 5 "https://wttr.in/${CITY}?format=j1" 2>/dev/null)" || return 1

    python3 - "$raw" <<'PY'
import json, sys
try:
    d = json.loads(sys.argv[1])
    cur = d["current_condition"][0]
    area = d["nearest_area"][0]["areaName"][0]["value"]
    code = int(cur["weatherCode"])
    icon = "󰖐"
    if code == 113: icon = "󰖙"
    elif code in (116, 119): icon = "󰖕"
    elif code in (122, 143, 248): icon = "󰖐"
    elif code >= 293 or code in (176, 263, 266): icon = "󰖗"
    elif code in (200, 386, 389): icon = "󰖓"
    elif code in (179, 227, 323, 326, 332, 338): icon = "󰖘"
    out = {
        "icon": icon,
        "temp": f"{cur['temp_C']}°C",
        "feels": f"Feels {cur['FeelsLikeC']}°C",
        "desc": cur["weatherDesc"][0]["value"],
        "humidity": f"󰖎 {cur['humidity']}%",
        "city": area
    }
    print(json.dumps(out))
except Exception:
    sys.exit(1)
PY
}

if data="$(fetch_weather)"; then
    printf '%s\n' "$data" | tee "$CACHE"
elif [ -f "$CACHE" ]; then
    cat "$CACHE"
else
    echo '{"icon":"󰖐","temp":"--°C","feels":"Offline","desc":"No connection","humidity":"󰖎 --%","city":"Weather"}'
fi
