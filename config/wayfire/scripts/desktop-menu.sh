#!/usr/bin/env bash
set -u

SCRIPTS_DIR="$HOME/.config/wayfire/scripts"

choice="$(cat <<'EOF' | fuzzel --dmenu --prompt="Desktop ❯ "
󰆍  Open Terminal
󰉋  Open Files
󰈹  Open Browser
󰀻  App Launcher
󰸉  Next Wallpaper
󰋩  Pick Wallpaper...
󰹑  Screenshot Region
󰖔  Toggle Desktop Widgets
󰒓  Settings Menu (Wi-Fi / Proxy / BT)
󰌾  Lock Screen
󰐥  Power Menu
EOF
)"

case "$choice" in
    *Terminal*)   exec "$SCRIPTS_DIR/workspace-utils.sh" term ;;
    *Files*)      exec "$SCRIPTS_DIR/workspace-utils.sh" files ;;
    *Browser*)    exec "$SCRIPTS_DIR/workspace-utils.sh" browser ;;
    *Launcher*)   exec "$SCRIPTS_DIR/workspace-utils.sh" launcher ;;
    *Next*)       exec "$SCRIPTS_DIR/wallpaper.sh" next ;;
    *Pick*)       exec "$SCRIPTS_DIR/wallpaper.sh" pick ;;
    *Screenshot*) exec "$SCRIPTS_DIR/screenshot.sh" region ;;
    *Widgets*)    eww open --toggle desktop_widgets ;;
    *Settings*)   exec "$SCRIPTS_DIR/settings-menu.sh" ;;
    *Lock*)       exec "$SCRIPTS_DIR/lock.sh" ;;
    *Power*)      exec "$SCRIPTS_DIR/settings-menu.sh" ;;
esac
