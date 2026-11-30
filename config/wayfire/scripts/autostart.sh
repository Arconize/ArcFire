#!/usr/bin/env bash
set -u

SCRIPTS_DIR="$HOME/.config/wayfire/scripts"

# 1. Propagate Wayland environment & restart XDG portals (fixes Browse/Open File dialogs)
export XDG_CURRENT_DESKTOP=Wayfire
if command -v dbus-update-activation-environment >/dev/null 2>&1; then
    dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP=Wayfire
fi
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP
    systemctl --user restart xdg-desktop-portal xdg-desktop-portal-gtk xdg-desktop-portal-wlr 2>/dev/null &
fi

# 1b. Polkit authentication agent (password prompts for privileged actions)
for agent in /usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 /usr/libexec/polkit-gnome-authentication-agent-1; do
    if [ -x "$agent" ]; then
        pgrep -f "$agent" >/dev/null || "$agent" &
        break
    fi
done

# 1c. Apply GTK theme settings inside the real session (the installer cannot always do this)
if command -v gsettings >/dev/null 2>&1; then
    (
        gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark'
        gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Dark'
        gsettings set org.gnome.desktop.interface cursor-theme 'Adwaita'
        gsettings set org.gnome.desktop.interface font-name 'Roboto 11'
    ) >/dev/null 2>&1 &
fi

# 2. Notifications (Mako)
if command -v mako >/dev/null 2>&1 && ! pgrep -x mako >/dev/null; then
    mako &
fi

# 3. Dynamic Wallpaper (awww / swww / swaybg)
"$SCRIPTS_DIR/wallpaper.sh" init &

# 4. Top Bar (Waybar)
if command -v waybar >/dev/null 2>&1 && ! pgrep -x waybar >/dev/null; then
    waybar &
fi

# 5. Clipboard History Watcher (wl-clipboard + cliphist)
if command -v wl-paste >/dev/null 2>&1 && command -v cliphist >/dev/null 2>&1; then
    pgrep -f "wl-paste.*cliphist" >/dev/null || wl-paste --watch cliphist store &
fi

# 6. Automatic Display Profiles (optional)
if command -v kanshi >/dev/null 2>&1 && ! pgrep -x kanshi >/dev/null; then
    kanshi &
fi

# 7. Idle & Standby Locking (Material You hyprlock)
if command -v swayidle >/dev/null 2>&1; then
    pkill -x swayidle 2>/dev/null || true
    swayidle -w \
        timeout 300 "bash -c '$SCRIPTS_DIR/lock.sh >/dev/null 2>&1 &'" \
        lock "bash -c '$SCRIPTS_DIR/lock.sh >/dev/null 2>&1 &'" \
        before-sleep "bash -c '$SCRIPTS_DIR/lock.sh >/dev/null 2>&1 & sleep 1.2'" &
fi

# 8. Eww Popups + Smart Intelli-Hide Dock + Draggable Desktop Layer & Right-Click Menu
"$HOME/.config/eww/scripts/eww-restart.sh" &
