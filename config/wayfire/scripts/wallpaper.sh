#!/usr/bin/env bash
set -u

WALL_DIR="${WALLPAPER_DIR:-$HOME/Pictures/Wallpapers}"
CACHE_DIR="$HOME/.cache/wayfire-wallpaper"
CURRENT_FILE="$CACHE_DIR/current"
AUTO_PID_FILE="$CACHE_DIR/auto.pid"
INTERVAL="${WALLPAPER_INTERVAL:-900}" # 15 minutes

mkdir -p "$CACHE_DIR" "$WALL_DIR"

# Detect wallpaper backend (awww -> swww -> swaybg)
detect_backend() {
    if command -v awww >/dev/null 2>&1; then
        echo "awww"
    elif command -v swww >/dev/null 2>&1; then
        echo "swww"
    elif command -v swaybg >/dev/null 2>&1; then
        echo "swaybg"
    else
        echo "none"
    fi
}

BACKEND="$(detect_backend)"

ensure_daemon() {
    case "$BACKEND" in
        awww)
            pgrep -x awww-daemon >/dev/null || (awww-daemon --quiet & sleep 0.4)
            ;;
        swww)
            pgrep -x swww-daemon >/dev/null || (swww-daemon --quiet & sleep 0.4)
            ;;
    esac
}

list_wallpapers() {
    find -L "$WALL_DIR" -maxdepth 3 -type f \
        \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' -o -iname '*.gif' \) \
        | sort
}

refresh_waybar() {
    pkill -RTMIN+8 waybar 2>/dev/null || true
}

apply_wallpaper() {
    local img="$1"
    [ -f "$img" ] || return 1

    ensure_daemon

    case "$BACKEND" in
        awww)
            awww img "$img" \
                --transition-type grow \
                --transition-pos 0.85,0.95 \
                --transition-fps 60 \
                --transition-duration 0.8 \
                --transition-bezier 0.25,1,0.5,1
            ;;
        swww)
            swww img "$img" \
                --transition-type grow \
                --transition-pos 0.85,0.95 \
                --transition-fps 60 \
                --transition-duration 0.8
            ;;
        swaybg)
            pkill -x swaybg 2>/dev/null || true
            swaybg -i "$img" -m fill &
            ;;
        *)
            notify-send "Wallpaper Error" "Install awww, swww, or swaybg."
            return 1
            ;;
    esac

    printf '%s\n' "$img" > "$CURRENT_FILE"
    refresh_waybar
}

step_wallpaper() {
    local direction="$1"
    mapfile -t walls < <(list_wallpapers)
    local count="${#walls[@]}"
    if [ "$count" -eq 0 ]; then
        notify-send "Wayfire Wallpapers" "No images found in $WALL_DIR"
        exit 0
    fi

    local current=""
    [ -f "$CURRENT_FILE" ] && current="$(cat "$CURRENT_FILE")"

    local idx=0
    for i in "${!walls[@]}"; do
        if [ "${walls[$i]}" = "$current" ]; then
            idx="$i"
            break
        fi
    done

    case "$direction" in
        next)   idx=$(( (idx + 1) % count )) ;;
        prev)   idx=$(( (idx - 1 + count) % count )) ;;
        random) idx=$(( RANDOM % count )) ;;
    esac

    apply_wallpaper "${walls[$idx]}"
}

pick_wallpaper() {
    mapfile -t walls < <(list_wallpapers)
    [ "${#walls[@]}" -eq 0 ] && { notify-send "Wayfire Wallpapers" "No images in $WALL_DIR"; exit 0; }

    local menu_cmd=""
    if command -v fuzzel >/dev/null 2>&1; then
        menu_cmd="fuzzel --dmenu --prompt='Wallpaper ❯ '"
    elif command -v rofi >/dev/null 2>&1; then
        menu_cmd="rofi -dmenu -i -p 'Wallpaper'"
    elif command -v wofi >/dev/null 2>&1; then
        menu_cmd="wofi --dmenu --prompt='Wallpaper'"
    else
        notify-send "Wallpaper Picker" "Install fuzzel, rofi, or wofi."
        exit 1
    fi

    local choice
    choice="$(printf '%s\n' "${walls[@]}" | sed "s|$WALL_DIR/||" | eval "$menu_cmd")"
    [ -n "$choice" ] && apply_wallpaper "$WALL_DIR/$choice"
}

is_auto_running() {
    [ -f "$AUTO_PID_FILE" ] && kill -0 "$(cat "$AUTO_PID_FILE")" 2>/dev/null
}

toggle_auto() {
    if is_auto_running; then
        kill "$(cat "$AUTO_PID_FILE")" 2>/dev/null || true
        rm -f "$AUTO_PID_FILE"
        notify-send "Wallpaper Cycle" "Auto-switching disabled"
    else
        (
            while true; do
                sleep "$INTERVAL"
                "$0" next
            done
        ) >/dev/null 2>&1 &
        echo "$!" > "$AUTO_PID_FILE"
        notify-send "Wallpaper Cycle" "Auto-switching every $((INTERVAL / 60))m"
    fi
    refresh_waybar
}

case "${1:-next}" in
    init)
        ensure_daemon
        if [ -f "$CURRENT_FILE" ] && [ -f "$(cat "$CURRENT_FILE")" ]; then
            apply_wallpaper "$(cat "$CURRENT_FILE")"
        else
            step_wallpaper next
        fi
        ;;
    next|prev|random) step_wallpaper "$1" ;;
    pick)             pick_wallpaper ;;
    toggle-auto)      toggle_auto ;;
    *)                echo "Usage: $0 {init|next|prev|random|pick|toggle-auto}" ;;
esac
