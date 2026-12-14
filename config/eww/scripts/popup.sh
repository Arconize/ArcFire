#!/usr/bin/env bash
set -u

ALL_POPUPS=(
    md3_calendar
    md3_wifi
    md3_control_center
    md3_power
    md3_desktop_menu
    md3_launcher
    md3_launcher_dock
)

close_all() {
    eww close popup_backdrop "${ALL_POPUPS[@]}" 2>/dev/null || true
    eww update wifi_pass_ssid="" 2>/dev/null || true
}

is_open() {
    eww active-windows 2>/dev/null | awk -F: '{gsub(/^[ \t]+|[ \t]+$/, "", $NF); print $NF}' | grep -Fxq "$1"
}

case "${1:-close}" in
    close|close-all)
        close_all
        ;;
    toggle)
        TARGET="${2:-}"
        [ -z "$TARGET" ] && exit 0
        if is_open "$TARGET"; then
            close_all
        else
            eww close "${ALL_POPUPS[@]}" 2>/dev/null || true
            eww open popup_backdrop 2>/dev/null || true
            eww open "$TARGET"
            # Auto-scan Wi-Fi whenever Wi-Fi popup opens
            if [ "$TARGET" = "md3_wifi" ]; then
                            "$HOME/.config/eww/scripts/wifi-ctl.py" scan &
                        elif [ "$TARGET" = "md3_control_center" ]; then
                            "$HOME/.config/eww/scripts/control-center.py" push &
                        fi
        fi
        ;;
    open)
        TARGET="${2:-}"
        [ -z "$TARGET" ] && exit 0
        eww close "${ALL_POPUPS[@]}" 2>/dev/null || true
        eww open popup_backdrop 2>/dev/null || true
        eww open "$TARGET"
        ;;
esac
