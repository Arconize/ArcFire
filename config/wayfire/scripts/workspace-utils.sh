#!/usr/bin/env bash
set -u
cd "$HOME" 2>/dev/null || true
# --- Customize your favorite workspace utilities here ---
TERMINAL="${TERMINAL:-foot}"
BROWSER="${BROWSER:-helium-browser}"
FILES="${FILES:-nautilus}"
MONITOR_CMD="${MONITOR_CMD:-btop}"
AUDIO_MIXER="${AUDIO_MIXER:-pavucontrol}"
SCRIPTS_DIR="$HOME/.config/wayfire/scripts"
EWW_SCRIPTS="$HOME/.config/eww/scripts"

# Use the first installed browser if the configured one is missing
if ! command -v "$BROWSER" >/dev/null 2>&1; then
    for _b in helium-browser firefox chromium; do
        if command -v "$_b" >/dev/null 2>&1; then BROWSER="$_b"; break; fi
    done
fi

# Load active system proxy environment if enabled
[ -f "$HOME/.config/wayfire/proxy.env" ] && source "$HOME/.config/wayfire/proxy.env"

launch_browser() {
    local proxy_flag=""
    if [ -f "$HOME/.config/wayfire/proxy.json" ]; then
        proxy_flag="$(python3 -c '
import json, os
d = json.load(open(os.path.expanduser("~/.config/wayfire/proxy.json")))
if d.get("enabled") and d.get("browser_url"):
    print("--proxy-server=" + d["browser_url"])
' 2>/dev/null || true)"
    fi
    if [ -n "$proxy_flag" ]; then
        exec "$BROWSER" "$proxy_flag"
    else
        exec "$BROWSER"
    fi
}

run_dmenu() {
    local prompt="$1"
    if command -v fuzzel >/dev/null 2>&1; then
        fuzzel --dmenu --prompt="${prompt} ❯ "
    elif command -v rofi >/dev/null 2>&1; then
        rofi -dmenu -i -p "$prompt"
    elif command -v wofi >/dev/null 2>&1; then
        wofi --dmenu --prompt="$prompt"
    fi
}

launch_app_menu() {
    if [ -x "$EWW_SCRIPTS/app-launcher.py" ]; then
        exec "$EWW_SCRIPTS/app-launcher.py" toggle
    elif command -v fuzzel >/dev/null 2>&1; then
        exec fuzzel
    elif command -v rofi >/dev/null 2>&1; then
        exec rofi -show drun
    elif command -v wofi >/dev/null 2>&1; then
        exec wofi --show drun
    fi
}

launch_clipboard() {
    if command -v cliphist >/dev/null 2>&1 && command -v wl-copy >/dev/null 2>&1; then
        cliphist list | run_dmenu "Clipboard" | cliphist decode | wl-copy
    else
        notify-send "Clipboard" "Install cliphist and wl-clipboard."
    fi
}

open_hub() {
    local selection
    selection="$(cat <<'EOF' | run_dmenu "Workspace"
󰆍  Terminal
󰛄  Helium Browser
󰉋  File Manager
󰍛  System Monitor (btop)
󰕾  Audio Mixer
󰅌  Clipboard History
󰸉  Wallpapers
󰑖  Toggle Wallpaper Auto-Cycle
󰹑  Screenshot Region
󰒓  Wayfire Settings
󰌾  Lock Screen
󰗼  Exit Wayfire
EOF
)"
    case "$selection" in
        *Terminal*)          exec "$TERMINAL" ;;
        *Browser*)           launch_browser ;;
        *File\ Manager*)     exec "$FILES" ;;
        *System\ Monitor*)   exec "$TERMINAL" -T "wayfire-btop" -e "$MONITOR_CMD" ;;
        *Audio\ Mixer*)      exec "$AUDIO_MIXER" ;;
        *Clipboard*)         launch_clipboard ;;
        *Wallpapers*)        exec "$EWW_SCRIPTS/control-center.py" open-page wall ;;
        *Toggle\ Wallpaper*) exec "$SCRIPTS_DIR/wallpaper.sh" toggle-auto ;;
        *Screenshot*)        exec "$SCRIPTS_DIR/screenshot.sh" region ;;
        *Settings*)          exec "$SCRIPTS_DIR/wayfire-settings.py" ;;
        *Lock\ Screen*)      exec "$SCRIPTS_DIR/lock.sh" ;;
        *Exit\ Wayfire*)     pkill -x wayfire ;;
    esac
}

case "${1:-menu}" in
    term)      exec "$TERMINAL" ;;
    launcher)  launch_app_menu ;;
    browser)   launch_browser ;;
    files)     exec "$FILES" ;;
    monitor)   exec "$TERMINAL" -T "wayfire-btop" -e "$MONITOR_CMD" ;;
    audio)     exec "$AUDIO_MIXER" ;;
    clipboard) launch_clipboard ;;
    menu)      open_hub ;;
    *)         echo "Usage: $0 {term|launcher|browser|files|monitor|audio|clipboard|menu}" ;;
esac
