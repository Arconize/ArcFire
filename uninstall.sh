#!/usr/bin/env bash
set -euo pipefail

MARKER="$HOME/.config/.arcfire-installed"
BACKUP=""
[ -f "$MARKER" ] && BACKUP="$(cat "$MARKER")"
# Older installs have no marker: the OLDEST backup is the original one.
[ -z "$BACKUP" ] && BACKUP="$(ls -dt "$HOME"/.config-backup-arcfire-* 2>/dev/null | tail -n1 || true)"

if [ -n "$BACKUP" ] && [ -d "$BACKUP" ] && [ -n "$(ls -A "$BACKUP" 2>/dev/null)" ]; then
    echo "Original configs will be restored from: $BACKUP"
else
    echo "No non-empty backup found - Arcfire files will be removed and nothing restored."
    BACKUP=""
fi

read -rp "Remove Arcfire and restore your previous configs? [y/N] " ans
[[ "${ans,,}" == "y" ]] || exit 0

for item in wayfire.ini wayfire waybar eww mako hypr/hyprlock.conf foot fuzzel gtk-4.0/gtk.css \
            xkb/symbols/ir_win xdg-desktop-portal/wayfire-portals.conf xdg-desktop-portal/portals.conf; do
    rm -rf "${HOME:?}/.config/$item"
done
rm -f "$HOME/.local/share/applications/wayfire-settings.desktop"

if [ -n "$BACKUP" ]; then
    cp -a "$BACKUP/." "$HOME/.config/"
fi

echo "Removing the session entry (needs sudo)..."
sudo rm -f /usr/local/bin/arcfire-session /usr/share/wayland-sessions/arcfire.desktop

rm -f "$MARKER"
echo "Done. Backup folder was kept: ${BACKUP:-none}. Log out and back in to apply."
