#!/usr/bin/env python3
import glob
import json
import os
import subprocess
import sys


WALL_DIR = os.environ.get("WALLPAPER_DIR", os.path.expanduser("~/Pictures/Wallpapers"))
PROXY_DIR = os.path.expanduser("~/.cache/wayfire-proxy")
PROXY_ENV = os.path.expanduser("~/.config/wayfire/proxy.env")
PROXY_STATE = os.path.join(PROXY_DIR, "state")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def get_state():
    # Wi-Fi
    wifi_on = run(["nmcli", "radio", "wifi"]).stdout.strip() == "enabled"
    wifi_name = "Off"
    if wifi_on:
        wifi_name = "On"
        for line in run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"]).stdout.splitlines():
            if line.startswith("yes:"):
                wifi_name = line.split(":", 1)[1][:12]
                break

    # Bluetooth
    bt_on = "Powered: yes" in run(["bluetoothctl", "show"]).stdout

    # Proxy
    proxy_txt = open(PROXY_STATE).read().strip() if os.path.exists(PROXY_STATE) else "OFF"
    proxy_on = proxy_txt != "OFF"

    # Night Light & DND
    night_on = run(["pgrep", "-x", "wlsunset"]).returncode == 0
    dnd_on = "do-not-disturb" in run(["makoctl", "mode"]).stdout

    # Auto Wallpaper
    pid_file = os.path.expanduser("~/.cache/wayfire-wallpaper/auto.pid")
    wall_auto = False
    if os.path.exists(pid_file):
        try:
            os.kill(int(open(pid_file).read().strip()), 0)
            wall_auto = True
        except Exception:
            pass

    # Volume
    vol_out = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]).stdout.strip()
    vol, muted = 50, "MUTED" in vol_out
    parts = vol_out.split()
    if len(parts) >= 2:
        try:
            vol = min(100, max(0, int(round(float(parts[1]) * 100))))
        except ValueError:
            pass

    # Brightness
    bright = 70
    b_out = run(["brightnessctl", "-m"]).stdout.strip()
    if b_out:
        fields = b_out.split(",")
        if len(fields) >= 4 and fields[3].endswith("%"):
            try:
                bright = int(fields[3].rstrip("%"))
            except ValueError:
                pass

    # Battery
    bat = ""
    bat_r = run(["sh", "-c", "d=$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -n1); [ -n \"$d\" ] && echo $(cat $d/capacity) $(cat $d/status)"]).stdout.strip()
    if bat_r:
        cap, *st = bat_r.split()
        icon = "󰂄" if (st and st[0] == "Charging") else "󰁹"
        bat = f"{icon} {cap}%"

    return {
        "wifi": wifi_on,
        "wifi_name": wifi_name,
        "bt": bt_on,
        "proxy": proxy_on,
        "proxy_text": proxy_txt,
        "night": night_on,
        "dnd": dnd_on,
        "wall_auto": wall_auto,
        "vol": vol,
        "muted": muted,
        "bright": bright,
        "bat": bat,
    }


def list_bt_devices():
    devs = []
    seen = set()
    for sub in ("Paired", ""):
        cmd = ["bluetoothctl", "devices"] + ([sub] if sub else [])
        for line in run(cmd).stdout.splitlines():
            if not line.startswith("Device "):
                continue
            parts = line.split(" ", 2)
            if len(parts) < 3:
                continue
            mac, name = parts[1], parts[2].strip()
            if mac in seen:
                continue
            seen.add(mac)
            info = run(["bluetoothctl", "info", mac]).stdout
            connected = "Connected: yes" in info
            paired = "Paired: yes" in info
            devs.append({
                "mac": mac,
                "name": name[:24],
                "connected": connected,
                "paired": paired,
            })
    devs.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
    return devs[:12]


def toggle_bt_device(mac):
    info = run(["bluetoothctl", "info", mac]).stdout
    if "Connected: yes" in info:
        run(["bluetoothctl", "disconnect", mac])
        run(["notify-send", "Bluetooth", f"Disconnected {mac}"])
    else:
        run(["bluetoothctl", "connect", mac])
        run(["notify-send", "Bluetooth", f"Connected {mac}"])
    push_bt()


def list_wallpapers():
    cur_file = os.path.expanduser("~/.cache/wayfire-wallpaper/current")
    current = open(cur_file).read().strip() if os.path.exists(cur_file) else ""
    walls = []
    if os.path.isdir(WALL_DIR):
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp", "*.gif"):
            for p in glob.glob(os.path.join(WALL_DIR, "**", ext), recursive=True):
                name = os.path.splitext(os.path.basename(p))[0]
                walls.append({
                    "path": p,
                    "name": name[:26],
                    "active": p == current,
                })
    walls.sort(key=lambda w: w["name"].lower())
    return walls[:40]


PROXY_JSON = os.path.expanduser("~/.config/wayfire/proxy.json")


def apply_proxy(proto, host, port):
    host, port = host.strip(), port.strip()
    if not host or not port:
        run(["notify-send", "Proxy", "Enter both Host and Port"])
        return
    os.makedirs(PROXY_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(PROXY_ENV), exist_ok=True)

    # socks5h:// tunnels DNS for curl/git/python; socks5:// is required by Chromium/Helium
    env_url = f"socks5h://{host}:{port}" if proto == "socks5" else f"http://{host}:{port}"
    browser_url = f"socks5://{host}:{port}" if proto == "socks5" else f"http://{host}:{port}"
    no_proxy = "localhost,127.0.0.1,::1"

    # 1. POSIX env file (Bash / Zsh / scripts)
    with open(PROXY_ENV, "w") as f:
        f.write(
            f'export http_proxy="{env_url}"\n'
            f'export https_proxy="{env_url}"\n'
            f'export HTTP_PROXY="{env_url}"\n'
            f'export HTTPS_PROXY="{env_url}"\n'
            f'export all_proxy="{env_url}"\n'
            f'export ALL_PROXY="{env_url}"\n'
            f'export no_proxy="{no_proxy}"\n'
            f'export NO_PROXY="{no_proxy}"\n'
        )

    # 2. Machine-readable JSON for Helium Browser & App Launcher
    with open(PROXY_JSON, "w") as f:
        json.dump({
            "enabled": True,
            "proto": proto,
            "host": host,
            "port": port,
            "env_url": env_url,
            "browser_url": browser_url,
            "no_proxy": no_proxy,
        }, f)

    # 3. Fish universal variables (updates ALL open & new Fish terminals instantly!)
    if run(["which", "fish"]).returncode == 0:
        fish_cmd = (
            f"set -Ux http_proxy '{env_url}'; set -Ux https_proxy '{env_url}'; "
            f"set -Ux HTTP_PROXY '{env_url}'; set -Ux HTTPS_PROXY '{env_url}'; "
            f"set -Ux all_proxy '{env_url}'; set -Ux ALL_PROXY '{env_url}'; "
            f"set -Ux no_proxy '{no_proxy}'; set -Ux NO_PROXY '{no_proxy}'"
        )
        run(["fish", "-c", fish_cmd])

    # 4. Systemd user & D-Bus environment (for portals & D-Bus activated apps)
    run([
        "systemctl", "--user", "set-environment",
        f"http_proxy={env_url}", f"https_proxy={env_url}",
        f"HTTP_PROXY={env_url}", f"HTTPS_PROXY={env_url}",
        f"all_proxy={env_url}", f"ALL_PROXY={env_url}",
        f"no_proxy={no_proxy}",
    ])

    # 5. GNOME / GTK gsettings
    run(["gsettings", "set", "org.gnome.system.proxy", "mode", "manual"])
    if proto == "socks5":
        run(["gsettings", "set", "org.gnome.system.proxy.http", "host", ""])
        run(["gsettings", "set", "org.gnome.system.proxy.https", "host", ""])
        run(["gsettings", "set", "org.gnome.system.proxy.socks", "host", host])
        run(["gsettings", "set", "org.gnome.system.proxy.socks", "port", port])
    else:
        run(["gsettings", "set", "org.gnome.system.proxy.socks", "host", ""])
        for k in ("http", "https"):
            run(["gsettings", "set", f"org.gnome.system.proxy.{k}", "host", host])
            run(["gsettings", "set", f"org.gnome.system.proxy.{k}", "port", port])

    with open(PROXY_STATE, "w") as f:
        f.write(f"ON ({browser_url})")
    run(["notify-send", "System Proxy", f"Enabled: {browser_url}\n(Restart open browsers to apply)"])
    push()


def disable_proxy():
    os.makedirs(PROXY_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(PROXY_ENV), exist_ok=True)
    with open(PROXY_ENV, "w") as f:
        f.write("unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY\n")
    with open(PROXY_JSON, "w") as f:
        json.dump({"enabled": False}, f)

    if run(["which", "fish"]).returncode == 0:
        run(["fish", "-c", "set -eU http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY"])

    run([
        "systemctl", "--user", "unset-environment",
        "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY",
    ])
    run(["gsettings", "set", "org.gnome.system.proxy", "mode", "none"])
    with open(PROXY_STATE, "w") as f:
        f.write("OFF")
    run(["notify-send", "System Proxy", "Disabled (Restart open browsers to apply)"])
    push()

def push():
    run(["eww", "update", f"cc_state={json.dumps(get_state())}"])


def push_bt():
    run(["eww", "update", f"bt_devices={json.dumps(list_bt_devices())}"])
    push()


def push_walls():
    run(["eww", "update", f"wall_list={json.dumps(list_wallpapers())}"])
    push()


def open_page(page):
    run([os.path.expanduser("~/.config/eww/scripts/popup.sh"), "open", "md3_control_center"])
    run(["eww", "update", f"cc_page={page}"])
    push()
    if page == "wifi":
        run([os.path.expanduser("~/.config/eww/scripts/wifi-ctl.py"), "scan"])
    elif page == "bt":
        push_bt()
    elif page == "wall":
        push_walls()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "state"
    if cmd == "state":
        print(json.dumps(get_state()))
    elif cmd == "open-page":
        open_page(sys.argv[2] if len(sys.argv) > 2 else "main")
    elif cmd == "set-page":
        page = sys.argv[2] if len(sys.argv) > 2 else "main"
        run(["eww", "update", f"cc_page={page}"])
        if page == "wifi":
            run([os.path.expanduser("~/.config/eww/scripts/wifi-ctl.py"), "scan"])
        elif page == "bt":
            push_bt()
        elif page == "wall":
            push_walls()
    elif cmd == "toggle-wifi":
        run(["nmcli", "radio", "wifi", "off" if get_state()["wifi"] else "on"])
        push()
    elif cmd == "toggle-bt":
        run(["bluetoothctl", "power", "off" if get_state()["bt"] else "on"])
        push_bt()
    elif cmd == "bt-scan":
        run(["bluetoothctl", "--timeout", "5", "scan", "on"])
        push_bt()
    elif cmd == "bt-toggle-dev" and len(sys.argv) > 2:
        toggle_bt_device(sys.argv[2])
    elif cmd == "proxy-apply" and len(sys.argv) > 4:
        apply_proxy(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "proxy-off":
        disable_proxy()
    elif cmd == "wall-set" and len(sys.argv) > 2:
        wall = sys.argv[2]
        # Apply via wallpaper.sh backend smoothly
        cache_dir = os.path.expanduser("~/.cache/wayfire-wallpaper")
        os.makedirs(cache_dir, exist_ok=True)
        if run(["which", "awww"]).returncode == 0:
            run(["awww", "img", wall, "--transition-type", "grow", "--transition-pos", "0.85,0.95", "--transition-fps", "60", "--transition-duration", "0.8"])
        elif run(["which", "swww"]).returncode == 0:
            run(["swww", "img", wall, "--transition-type", "grow", "--transition-fps", "60", "--transition-duration", "0.8"])
        with open(os.path.join(cache_dir, "current"), "w") as f:
            f.write(wall + "\n")
        link = os.path.join(cache_dir, "current_wall")
        try:
            os.remove(link)
        except FileNotFoundError:
            pass
        os.symlink(wall, link)
        run(["pkill", "-RTMIN+8", "waybar"])
        push_walls()
    elif cmd == "toggle-night":
        if run(["pgrep", "-x", "wlsunset"]).returncode == 0:
            run(["pkill", "-x", "wlsunset"])
        else:
            subprocess.Popen(["wlsunset", "-T", "4500"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        push()
    elif cmd == "toggle-dnd":
        run(["makoctl", "mode", "-t", "do-not-disturb"])
        push()
    elif cmd == "toggle-mute":
        run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])
        push()
    elif cmd == "set-vol" and len(sys.argv) > 2:
        val = max(0, min(100, int(float(sys.argv[2]))))
        run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{val}%"])
        push()
    elif cmd == "set-bright" and len(sys.argv) > 2:
        val = max(5, min(100, int(float(sys.argv[2]))))
        run(["brightnessctl", "set", f"{val}%"])
        push()
