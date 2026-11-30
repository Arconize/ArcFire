#!/usr/bin/env bash
set -u

pkill -f "wayfire-apps.py" 2>/dev/null || true
pkill -f "desktop-layer.py" 2>/dev/null || true
eww kill 2>/dev/null || true
pkill -x eww 2>/dev/null || true
sleep 0.3

nohup eww daemon >/dev/null 2>&1 &
sleep 0.6

eww open dock_trigger
nohup "$HOME/.config/eww/scripts/wayfire-apps.py" daemon >/dev/null 2>&1 &
nohup "$HOME/.config/wayfire/scripts/desktop-layer.py" >/dev/null 2>&1 &
