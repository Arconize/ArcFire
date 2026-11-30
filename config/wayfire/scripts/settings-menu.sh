#!/usr/bin/env bash
set -u

SCRIPTS_DIR="$HOME/.config/wayfire/scripts"
PROXY_DIR="$HOME/.cache/wayfire-proxy"
PROXY_ENV="$HOME/.config/wayfire/proxy.env"
PROXY_STATE="$PROXY_DIR/state"
mkdir -p "$PROXY_DIR" "$(dirname "$PROXY_ENV")"

menu() {
    local prompt="$1"
    fuzzel --dmenu --prompt="${prompt} ❯ "
}

prompt_input() {
    local prompt="$1"
    local mode="${2:-text}"
    if [ "$mode" = "password" ]; then
        fuzzel --dmenu --password --lines=0 --prompt="${prompt} ❯ " < /dev/null
    else
        fuzzel --dmenu --lines=0 --prompt="${prompt} ❯ " < /dev/null
    fi
}

# --- 1. NETWORK (NetworkManager / nmcli) ---
menu_network() {
    if ! command -v nmcli >/dev/null 2>&1; then
        notify-send "Network" "Install NetworkManager (nmcli)."
        return
    fi

    local wifi_state active_conn
    wifi_state="$(nmcli radio wifi)"
    active_conn="$(nmcli -t -f NAME,TYPE connection show --active | head -n1)"

    local choice
    choice="$(cat <<EOF | menu "Network (${active_conn:-Offline})"
󰤨  Toggle Wi-Fi (Currently: $wifi_state)
󰤯  Scan & Connect Wi-Fi
󰩟  Show IP Addresses
󰌙  Disconnect Active Connection
󰁍  Back
EOF
)"
    case "$choice" in
        *Toggle\ Wi-Fi*)
            [ "$wifi_state" = "enabled" ] && nmcli radio wifi off || nmcli radio wifi on
            notify-send "Wi-Fi" "Wi-Fi toggled"
            menu_network
            ;;
        *Scan*)
            notify-send "Wi-Fi" "Scanning networks..."
            local ssid pass
            ssid="$(nmcli -t --escape no -f SIGNAL,SECURITY,SSID dev wifi list --rescan yes \
                | awk -F: '{ s=$3; for (i=4;i<=NF;i++) s=s ":" $i; if (s != "") printf "%s  (%s%% %s)\n", s, $1, $2 }' \
                | sort -u | menu "Select Wi-Fi" | sed 's/  ([0-9]*% [^)]*)$//')"
            [ -z "$ssid" ] && { menu_network; return; }
            if nmcli connection show "$ssid" >/dev/null 2>&1; then
                nmcli connection up "$ssid" && notify-send "Wi-Fi" "Connected to $ssid"
            else
                pass="$(prompt_input "Password for $ssid" password)"
                [ -n "$pass" ] && nmcli dev wifi connect "$ssid" password "$pass" \
                    && notify-send "Wi-Fi" "Connected to $ssid" \
                    || notify-send "Wi-Fi" "Failed to connect to $ssid"
            fi
            ;;
        *IP\ Addresses*)
            notify-send "Network Info" "$(ip -brief addr show up | awk '{print $1 ": " $3}')"
            ;;
        *Disconnect*)
            local dev
            dev="$(nmcli -t -f DEVICE,STATE dev | awk -F: '$2=="connected"{print $1; exit}')"
            [ -n "$dev" ] && nmcli dev disconnect "$dev" && notify-send "Network" "Disconnected $dev"
            ;;
        *Back*) main_menu ;;
    esac
}

# --- 2. SYSTEM PROXY ---
get_proxy_status() {
    [ -f "$PROXY_STATE" ] && cat "$PROXY_STATE" || echo "OFF"
}

apply_proxy_off() {
    cat <<'EOF' > "$PROXY_ENV"
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
EOF
    if command -v gsettings >/dev/null 2>&1; then
        gsettings set org.gnome.system.proxy mode 'none' 2>/dev/null || true
    fi
    echo "OFF" > "$PROXY_STATE"
    notify-send "System Proxy" "Proxy disabled"
    pkill -RTMIN+9 waybar 2>/dev/null || true
}

apply_proxy_on() {
    local host="$1" port="$2" proto="${3:-http}"
    local url="${proto}://${host}:${port}"
    cat <<EOF > "$PROXY_ENV"
export http_proxy="$url"
export https_proxy="$url"
export HTTP_PROXY="$url"
export HTTPS_PROXY="$url"
export all_proxy="$url"
export ALL_PROXY="$url"
export no_proxy="localhost,127.0.0.1,::1"
EOF
    if command -v gsettings >/dev/null 2>&1; then
        gsettings set org.gnome.system.proxy mode 'manual' 2>/dev/null || true
        if [ "$proto" = "socks5" ]; then
            gsettings set org.gnome.system.proxy.socks host "$host" 2>/dev/null || true
            gsettings set org.gnome.system.proxy.socks port "$port" 2>/dev/null || true
        else
            gsettings set org.gnome.system.proxy.http host "$host" 2>/dev/null || true
            gsettings set org.gnome.system.proxy.http port "$port" 2>/dev/null || true
            gsettings set org.gnome.system.proxy.https host "$host" 2>/dev/null || true
            gsettings set org.gnome.system.proxy.https port "$port" 2>/dev/null || true
        fi
    fi
    echo "ON ($url)" > "$PROXY_STATE"
    notify-send "System Proxy" "Enabled: $url"
    pkill -RTMIN+9 waybar 2>/dev/null || true
}

menu_proxy() {
    local status choice
    status="$(get_proxy_status)"
    choice="$(cat <<EOF | menu "Proxy ($status)"
󰒄  Disable Proxy
󰖟  Set HTTP/HTTPS Proxy
󰛳  Set SOCKS5 Proxy (e.g. 127.0.0.1:1080)
󰁍  Back
EOF
)"
    case "$choice" in
        *Disable*) apply_proxy_off ;;
        *HTTP*)
            local host port
            host="$(prompt_input "Proxy Host (e.g. 127.0.0.1)")"
            [ -z "$host" ] && return
            port="$(prompt_input "Proxy Port (e.g. 8080)")"
            [ -n "$port" ] && apply_proxy_on "$host" "$port" "http"
            ;;
        *SOCKS5*)
            local host port
            host="$(prompt_input "SOCKS5 Host (e.g. 127.0.0.1)")"
            [ -z "$host" ] && return
            port="$(prompt_input "SOCKS5 Port (e.g. 1080)")"
            [ -n "$port" ] && apply_proxy_on "$host" "$port" "socks5"
            ;;
        *Back*) main_menu ;;
    esac
}

# --- 3. BLUETOOTH ---
menu_bluetooth() {
    if ! command -v bluetoothctl >/dev/null 2>&1; then
        notify-send "Bluetooth" "Install bluez-utils (bluetoothctl)."
        return
    fi
    local powered choice
    powered="$(bluetoothctl show | awk '/Powered:/{print $2}')"
    choice="$(cat <<EOF | menu "Bluetooth ($powered)"
󰂯  Toggle Bluetooth (Currently: $powered)
󰂱  Connect / Disconnect Paired Device
󰁍  Back
EOF
)"
    case "$choice" in
        *Toggle*)
            [ "$powered" = "yes" ] && bluetoothctl power off || bluetoothctl power on
            notify-send "Bluetooth" "Bluetooth power toggled"
            menu_bluetooth
            ;;
        *Paired*)
            local dev mac
            dev="$(bluetoothctl devices Paired | sed 's/^Device //' | menu "Bluetooth Devices")"
            [ -z "$dev" ] && return
            mac="$(awk '{print $1}' <<< "$dev")"
            if bluetoothctl info "$mac" | grep -q "Connected: yes"; then
                bluetoothctl disconnect "$mac" && notify-send "Bluetooth" "Disconnected $dev"
            else
                bluetoothctl connect "$mac" && notify-send "Bluetooth" "Connected $dev"
            fi
            ;;
        *Back*) main_menu ;;
    esac
}

# --- 4. WALLPAPER ---
menu_wallpaper() {
    local choice
    choice="$(cat <<'EOF' | menu "Wallpaper"
󰒭  Next Wallpaper
󰒮  Previous Wallpaper
󰸉  Pick Wallpaper
󰑖  Toggle Auto-Cycle
󰁍  Back
EOF
)"
    case "$choice" in
        *Next*)     "$SCRIPTS_DIR/wallpaper.sh" next ;;
        *Previous*) "$SCRIPTS_DIR/wallpaper.sh" prev ;;
        *Pick*)     "$SCRIPTS_DIR/wallpaper.sh" pick ;;
        *Auto*)     "$SCRIPTS_DIR/wallpaper.sh" toggle-auto ;;
        *Back*)     main_menu ;;
    esac
}

# --- 5. AUDIO ---
menu_audio() {
    local choice
    choice="$(cat <<'EOF' | menu "Audio"
󰖁  Toggle Mute
󰕾  Volume 100%
󰖀  Volume 60%
󰕿  Volume 30%
󰓃  Open Audio Mixer (pavucontrol)
󰁍  Back
EOF
)"
    case "$choice" in
        *Mute*)  wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle ;;
        *100%*)  wpctl set-volume @DEFAULT_AUDIO_SINK@ 1.0 ;;
        *60%*)   wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.6 ;;
        *30%*)   wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.3 ;;
        *Mixer*) exec pavucontrol ;;
        *Back*)  main_menu ;;
    esac
}

# --- 6. DISPLAY & APPEARANCE ---
menu_display() {
    local night="OFF"
    pgrep -x wlsunset >/dev/null && night="ON"
    local choice
    choice="$(cat <<EOF | menu "Display"
󰃠  Brightness 100%
󰃟  Brightness 60%
󰃞  Brightness 25%
󰖔  Toggle Night Light ($night)
󰄀  Screenshot Region
󰁍  Back
EOF
)"
    case "$choice" in
        *100%*)       brightnessctl set 100% ;;
        *60%*)        brightnessctl set 60% ;;
        *25%*)        brightnessctl set 25% ;;
        *Night*)
            if pgrep -x wlsunset >/dev/null; then
                pkill -x wlsunset && notify-send "Display" "Night Light OFF"
            else
                wlsunset -T 4500 & notify-send "Display" "Night Light ON (4500K)"
            fi
            ;;
        *Screenshot*) "$SCRIPTS_DIR/screenshot.sh" region ;;
        *Back*)       main_menu ;;
    esac
}

# --- 7. POWER ---
menu_power() {
    local choice
    choice="$(cat <<'EOF' | menu "Power"
󰌾  Lock Screen
󰤄  Suspend
󰜉  Reboot
󰐥  Power Off
󰗼  Log Out (Exit Wayfire)
󰁍  Back
EOF
)"
    case "$choice" in
        *Lock*)     exec "$SCRIPTS_DIR/lock.sh" ;;
        *Suspend*)  "$SCRIPTS_DIR/lock.sh" & sleep 0.5 && systemctl suspend ;;
        *Reboot*)   systemctl reboot ;;
        *Power*)    systemctl poweroff ;;
        *Log\ Out*) pkill -x wayfire ;;
        *Back*)     main_menu ;;
    esac
}

# --- MAIN HUB ---
main_menu() {
    local proxy_st
    proxy_st="$(get_proxy_status)"
    local choice
    choice="$(cat <<EOF | menu "Settings"
󰤨  Network & Wi-Fi
󰒄  Proxy  [$proxy_st]
󰂯  Bluetooth
󰸉  Wallpaper & Theme
󰕾  Audio
󰍹  Display & Night Light
󰐥  Power & Lock
EOF
)"
    case "$choice" in
        *Network*)   menu_network ;;
        *Proxy*)     menu_proxy ;;
        *Bluetooth*) menu_bluetooth ;;
        *Wallpaper*) menu_wallpaper ;;
        *Audio*)     menu_audio ;;
        *Display*)   menu_display ;;
        *Power*)     menu_power ;;
    esac
}

main_menu
