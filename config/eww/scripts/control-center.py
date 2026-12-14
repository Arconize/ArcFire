#!/usr/bin/env python3
import glob
import json
import os
import subprocess
import sys

WALL_DIR = os.environ.get("WALLPAPER_DIR", os.path.expanduser("~/Pictures/Wallpapers"))
PROXY_DIR = os.path.expanduser("~/.cache/wayfire-proxy")
PROXY_ENV = os.path.expanduser("~/.config/wayfire/proxy.env")
PROXY_JSON = os.path.expanduser("~/.config/wayfire/proxy.json")
PROXY_STATE = os.path.join(PROXY_DIR, "state")


def run(cmd, timeout=2.0):
    try:
        return subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(cmd, 1, "", "")


def bt_adapter_path():
    for p in sorted(glob.glob("/sys/class/bluetooth/hci*")):
        name = os.path.basename(p)
        if ":" not in name:
            return f"/org/bluez/{name}"
    return "/org/bluez/hci0"


def is_bt_powered():
    path = bt_adapter_path()
    r = run(["busctl", "get-property", "org.bluez", path, "org.bluez.Adapter1", "Powered"], timeout=1.0)
    if r.returncode == 0:
        return "true" in r.stdout.lower()
    return "Powered: yes" in run(["bluetoothctl", "show"], timeout=1.5).stdout


def set_bt_powered(enable):
    path = bt_adapter_path()
    if enable:
        run(["rfkill", "unblock", "bluetooth"], timeout=1.5)
    r = run(
        [
            "busctl", "set-property", "org.bluez", path,
            "org.bluez.Adapter1", "Powered", "b", "true" if enable else "false",
        ],
        timeout=2.0,
    )
    if r.returncode != 0:
        run(["bluetoothctl", "power", "on" if enable else "off"], timeout=3.0)


def get_state():
    # Wi-Fi (instant active connection lookup — no radio scan delay)
    wifi_on = run(["nmcli", "radio", "wifi"]).stdout.strip() == "enabled"
    wifi_name = "Off"
    if wifi_on:
        wifi_name = "On"
        r = run(["nmcli", "-t", "--escape", "no", "-f", "TYPE,NAME", "connection", "show", "--active"])
        for line in r.stdout.splitlines():
            if line.startswith("802-11-wireless:"):
                wifi_name = line.split(":", 1)[1][:15]
                break

    # Bluetooth (direct BlueZ D-Bus via busctl — fast, never hangs)
    bt_on = is_bt_powered()

    # Proxy
    proxy_txt = open(PROXY_STATE).read().strip() if os.path.exists(PROXY_STATE) else "OFF"
    proxy_on = proxy_txt != "OFF"

    # Night Light & Do Not Disturb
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

    # Volume (PipeWire / wpctl)
    vol_out = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]).stdout.strip()
    vol, muted = 50, "MUTED" in vol_out
    parts = vol_out.split()
    if len(parts) >= 2:
        try:
            vol = min(100, max(0, int(round(float(parts[1]) * 100))))
        except ValueError:
            pass

    # Brightness (brightnessctl)
    bright = 70
    b_out = run(["brightnessctl", "-m"]).stdout.strip()
    if b_out:
        fields = b_out.split(",")
        if len(fields) >= 4 and fields[3].endswith("%"):
            try:
                bright = int(fields[3].rstrip("%"))
            except ValueError:
                pass

    # Battery (pure Python — instant, zero subprocess overhead)
    bat = ""
    bat_dirs = sorted(glob.glob("/sys/class/power_supply/BAT*"))
    if bat_dirs:
        try:
            cap = open(os.path.join(bat_dirs[0], "capacity")).read().strip()
            st = open(os.path.join(bat_dirs[0], "status")).read().strip()
            icon = "󰂄" if st == "Charging" else "󰁹"
            bat = f"{icon} {cap}%"
        except OSError:
            pass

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
        for line in run(cmd, timeout=2.0).stdout.splitlines():
            if not line.startswith("Device "):
                continue
            parts = line.split(" ", 2)
            if len(parts) < 3:
                continue
            mac, name = parts[1], parts[2].strip()
            if mac in seen:
                continue
            seen.add(mac)
            info = run(["bluetoothctl", "info", mac], timeout=1.5).stdout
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
    info = run(["bluetoothctl", "info", mac], timeout=2.0).stdout
    if "Connected: yes" in info:
        run(["bluetoothctl", "disconnect", mac], timeout=6.0)
        run(["notify-send", "Bluetooth", f"Disconnected {mac}"])
    else:
        if "Paired: yes" not in info:
            run(["notify-send", "Bluetooth", f"Pairing {mac}..."])
            run(["bluetoothctl", "pair", mac], timeout=12.0)
            run(["bluetoothctl", "trust", mac], timeout=3.0)
        res = run(["bluetoothctl", "connect", mac], timeout=10.0)
        msg = f"Connected {mac}" if res.returncode == 0 else f"Failed to connect {mac}"
        run(["notify-send", "Bluetooth", msg])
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

    # 3. Fish universal variables (updates ALL open & new Fish terminals live)
    if run(["which", "fish"]).returncode == 0:
        fish_cmd = (
            f"set -Ux http_proxy '{env_url}'; set -Ux https_proxy '{env_url}'; "
            f"set -Ux HTTP_PROXY '{env_url}'; set -Ux HTTPS_PROXY '{env_url}'; "
            f"set -Ux all_proxy '{env_url}'; set -Ux ALL_PROXY '{env_url}'; "
            f"set -Ux no_proxy '{no_proxy}'; set -Ux NO_PROXY '{no_proxy}'"
        )
        run(["fish", "-c", fish_cmd], timeout=3.0)

    # 4. Systemd user environment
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
        run(["fish", "-c", "set -eU http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY"], timeout=3.0)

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
        run([os.path.expanduser("~/.config/eww/scripts/wifi-ctl.py"), "scan"], timeout=8.0)
    elif page == "bt":
        push_bt()
    elif page == "wall":
        push_walls()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "state"
    if cmd == "state":
        print(json.dumps(get_state()))
    elif cmd == "push":
        push()
    elif cmd == "open-page":
        open_page(sys.argv[2] if len(sys.argv) > 2 else "main")
    elif cmd == "set-page":
        page = sys.argv[2] if len(sys.argv) > 2 else "main"
        run(["eww", "update", f"cc_page={page}"])
        if page == "wifi":
            run([os.path.expanduser("~/.config/eww/scripts/wifi-ctl.py"), "scan"], timeout=8.0)
        elif page == "bt":
            push_bt()
        elif page == "wall":
            push_walls()
    elif cmd == "toggle-wifi":
        run(["nmcli", "radio", "wifi", "off" if get_state()["wifi"] else "on"])
        push()
    elif cmd == "toggle-bt":
        set_bt_powered(not is_bt_powered())
        push_bt()
    elif cmd == "bt-scan":
        set_bt_powered(True)
        run(["notify-send", "Bluetooth", "Scanning for 5 seconds..."])
        run(["bluetoothctl", "--timeout", "5", "scan", "on"], timeout=8.0)
        push_bt()
    elif cmd == "bt-toggle-dev" and len(sys.argv) > 2:
        toggle_bt_device(sys.argv[2])
    elif cmd == "proxy-apply" and len(sys.argv) > 4:
        apply_proxy(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "proxy-off":
        disable_proxy()
    elif cmd == "wall-set" and len(sys.argv) > 2:
        wall = sys.argv[2]
        cache_dir = os.path.expanduser("~/.cache/wayfire-wallpaper")
        os.makedirs(cache_dir, exist_ok=True)
        if run(["which", "awww"]).returncode == 0:
            run(["awww", "img", wall, "--transition-type", "grow", "--transition-pos", "0.85,0.95", "--transition-fps", "60", "--transition-duration", "0.8"], timeout=4.0)
        elif run(["which", "swww"]).returncode == 0:
            run(["swww", "img", wall, "--transition-type", "grow", "--transition-fps", "60", "--transition-duration", "0.8"], timeout=4.0)
        elif run(["which", "swaybg"]).returncode == 0:
            run(["pkill", "-x", "swaybg"])
            subprocess.Popen(["swaybg", "-i", wall, "-m", "fill"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
