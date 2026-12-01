#!/usr/bin/env bash
set -u

CACHE_DIR="$HOME/.cache/wayfire-wallpaper"
WALL_LINK="$CACHE_DIR/current_wall"
mkdir -p "$CACHE_DIR"

# Sync active wallpaper
if [ -f "$CACHE_DIR/current" ] && [ -f "$(cat "$CACHE_DIR/current")" ]; then
    ln -sf "$(cat "$CACHE_DIR/current")" "$WALL_LINK"
elif command -v awww >/dev/null 2>&1; then
    LIVE="$(awww query 2>/dev/null | sed -n 's/.*image: //p' | head -n1)"
    [ -f "$LIVE" ] && ln -sf "$LIVE" "$WALL_LINK"
elif command -v swww >/dev/null 2>&1; then
    LIVE="$(swww query 2>/dev/null | sed -n 's/.*image: //p' | head -n1)"
    [ -f "$LIVE" ] && ln -sf "$LIVE" "$WALL_LINK"
fi

if [ ! -f "$WALL_LINK" ] && command -v grim >/dev/null 2>&1; then
    grim "$WALL_LINK"
fi

run_material_swaylock() {
    pgrep -x swaylock >/dev/null && exit 0
    local opts=(
        --font "Roboto"
        --color 141218
        --inside-color 1d1b20cc
        --inside-clear-color 4f378bcc
        --inside-ver-color 4f378bcc
        --inside-wrong-color 8c1d18cc
        --ring-color d0bcff88
        --ring-clear-color d0bcffff
        --ring-ver-color d0bcffff
        --ring-wrong-color f2b8b5ff
        --key-hl-color efb8c8ff
        --bs-hl-color f2b8b5ff
        --text-color e6e0e9ff
        --text-clear-color eaddffff
        --text-ver-color eaddffff
        --text-wrong-color f2b8b5ff
        --layout-bg-color 1d1b20cc
        --layout-border-color d0bcff44
        --layout-text-color eaddffff
        --line-color 00000000
        --separator-color 00000000
        --indicator-radius 90
        --indicator-thickness 8
    )
    if [ -f "$WALL_LINK" ]; then
        swaylock -f -i "$WALL_LINK" -s fill "${opts[@]}" && exit 0
    fi
    exec swaylock -f "${opts[@]}"
}

# Inside a VM: use crash-proof Material swaylock (hyprlock requires hardware GLES3 / VirGL)
if command -v systemd-detect-virt >/dev/null 2>&1 && systemd-detect-virt --quiet; then
    if command -v swaylock >/dev/null 2>&1; then
        run_material_swaylock
    fi
fi

# On real hardware: use Google Material You hyprlock (with swaylock fallback)
if command -v hyprlock >/dev/null 2>&1; then
    pgrep -x hyprlock >/dev/null && exit 0
    exec hyprlock
elif command -v swaylock >/dev/null 2>&1; then
    run_material_swaylock
fi
