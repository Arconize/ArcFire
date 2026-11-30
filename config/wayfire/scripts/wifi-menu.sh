#!/usr/bin/env bash
set -u

menu() { fuzzel --dmenu --prompt="$1 ❯ "; }

case "${1:-scan}" in
    toggle)
        state="$(nmcli radio wifi)"
        [ "$state" = "enabled" ] && nmcli radio wifi off || nmcli radio wifi on
        notify-send "Wi-Fi" "Wi-Fi toggled"
        ;;
    ip)
        notify-send "Network Info" "$(ip -brief addr show up | awk '{print $1 ": " $3}')"
        ;;
    disconnect)
        dev="$(nmcli -t -f DEVICE,STATE dev | awk -F: '$2=="connected"{print $1; exit}')"
        [ -n "$dev" ] && nmcli dev disconnect "$dev" && notify-send "Wi-Fi" "Disconnected $dev"
        ;;
    scan)
        notify-send "Wi-Fi" "Scanning networks..."
        choice="$(nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY dev wifi list --rescan yes \
            | awk -F: '$2 != "" { mark=($1=="*" ? "✓ " : "  "); printf "%s%s  (%s%% %s)\n", mark, $2, $3, $4 }' \
            | sort -u | menu "Wi-Fi")"
        [ -z "$choice" ] && exit 0
        ssid="$(echo "$choice" | sed 's/^[✓ ]*//' | awk '{print $1}')"

        if nmcli connection show "$ssid" >/dev/null 2>&1; then
            nmcli connection up "$ssid" && notify-send "Wi-Fi" "Connected to $ssid"
        else
            pass="$(fuzzel --dmenu --password --lines=0 --prompt="Password for $ssid ❯ " < /dev/null)"
            [ -n "$pass" ] && nmcli dev wifi connect "$ssid" password "$pass" \
                && notify-send "Wi-Fi" "Connected to $ssid" \
                || notify-send "Wi-Fi" "Failed to connect to $ssid"
        fi
        ;;
esac
