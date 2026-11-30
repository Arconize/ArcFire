#!/usr/bin/env python3
import json
import subprocess
import sys


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def wifi_state():
    enabled = run(["nmcli", "radio", "wifi"]).stdout.strip() == "enabled"
    active = ""
    ip = "Offline"
    r = run(["nmcli", "-t", "--escape", "no", "-f", "ACTIVE,SSID", "dev", "wifi"])
    for line in r.stdout.splitlines():
        if line.startswith("yes:"):
            active = line.split(":", 1)[1]
            break
    ip_r = run(["sh", "-c", "ip -4 -brief addr show up | awk '$1!=\"lo\"{print $3; exit}'"])
    if ip_r.stdout.strip():
        ip = ip_r.stdout.strip().split("/")[0]
    return {"enabled": enabled, "active": active or "Disconnected", "ip": ip}


def sig_icon(sig):
    s = int(sig) if str(sig).isdigit() else 0
    if s >= 75:
        return "󰤨"
    if s >= 50:
        return "󰤥"
    if s >= 25:
        return "󰤢"
    return "󰤟"


def list_networks(rescan=False):
    cmd = ["nmcli", "-t", "--escape", "no", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "dev", "wifi", "list"]
    if rescan:
        cmd += ["--rescan", "yes"]
    r = run(cmd)
    seen = set()
    nets = []
    for line in r.stdout.splitlines():
        parts = line.split(":", 3)  # SSID is last, so ':' inside an SSID stays intact
        if len(parts) < 4:
            continue
        in_use, sig, sec, ssid = parts[0] == "*", parts[1], parts[2], parts[3].strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        nets.append({
            "ssid": ssid,
            "signal": sig,
            "icon": sig_icon(sig),
            "secured": bool(sec and sec != "--"),
            "active": in_use,
        })
    nets.sort(key=lambda x: (not x["active"], -(int(x["signal"]) if x["signal"].isdigit() else 0)))
    return nets[:10]


def select_network(ssid):
    # If saved profile exists, connect immediately; otherwise open inline password input in Eww
    if run(["nmcli", "connection", "show", ssid]).returncode == 0:
        res = run(["nmcli", "connection", "up", ssid])
        msg = f"Connected to {ssid}" if res.returncode == 0 else f"Failed: {ssid}"
        run(["notify-send", "Wi-Fi", msg])
        run(["eww", "update", "wifi_pass_ssid="])
        refresh_eww()
    else:
        run(["eww", "update", f"wifi_pass_ssid={ssid}"])


def connect_with_pass(ssid, password):
    res = run(["nmcli", "dev", "wifi", "connect", ssid, "password", password])
    msg = f"Connected to {ssid}" if res.returncode == 0 else f"Wrong password for {ssid}"
    run(["notify-send", "Wi-Fi", msg])
    run(["eww", "update", "wifi_pass_ssid="])
    refresh_eww()


def refresh_eww(rescan=False):
    run(["eww", "update", f"wifi_info={json.dumps(wifi_state())}"])
    run(["eww", "update", f"wifi_nets={json.dumps(list_networks(rescan))}"])


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "info"
    if cmd == "info":
        print(json.dumps(wifi_state()))
    elif cmd == "list":
        print(json.dumps(list_networks(False)))
    elif cmd == "scan":
        refresh_eww(True)
    elif cmd == "toggle":
        st = wifi_state()["enabled"]
        run(["nmcli", "radio", "wifi", "off" if st else "on"])
        refresh_eww(False)
    elif cmd == "select" and len(sys.argv) > 2:
        select_network(sys.argv[2])
    elif cmd == "connect" and len(sys.argv) > 3:
        connect_with_pass(sys.argv[2], sys.argv[3])
    elif cmd == "disconnect":
        dev = run(["sh", "-c", "nmcli -t -f DEVICE,TYPE,STATE dev | awk -F: '$2==\"wifi\" && $3==\"connected\"{print $1; exit}'"]).stdout.strip()
        if dev:
            run(["nmcli", "dev", "disconnect", dev])
            run(["notify-send", "Wi-Fi", f"Disconnected {dev}"])
        refresh_eww(False)
