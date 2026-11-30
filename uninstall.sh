#!/usr/bin/env bash
set -euo pipefail

LATEST="$(ls -dt "$HOME"/.config-backup-arcfire-* 2>/dev/null | head -n1 || true)"
if [ -z "$LATEST" ]; then
    echo "No ~/.config-backup-arcfire-* backup folder found to restore."
    exit 1
fi

read -rp "Restore backup from $LATEST into ~/.config? [y/N] " ans
[[ "${ans,,}" == "y" ]] || exit 0

cp -a "$LATEST/"* "$HOME/.config/"
rm -f "$HOME/.local/share/applications/wayfire-settings.desktop"
echo "Backup restored from $LATEST. Log out and back in to apply."
