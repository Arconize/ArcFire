#!/usr/bin/env python3
import glob
import json
import os
import socket
import sys
import time


def find_socket():
    env_sock = os.environ.get("WAYFIRE_SOCKET")
    if env_sock and os.path.exists(env_sock):
        return env_sock
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    for pattern in (os.path.join(runtime, "wayfire-*.socket"), "/tmp/wayfire-*.socket"):
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches[-1]
    return None


def recv_exact(sock, size):
    buf = bytearray()
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise ConnectionError("IPC socket closed")
        buf.extend(chunk)
    return bytes(buf)


def ipc_call(method, data=None):
    path = find_socket()
    if not path:
        return None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(2.0)
        s.connect(path)
        payload = json.dumps({"method": method, "data": data or {}}).encode("utf-8")
        s.sendall(len(payload).to_bytes(4, "little") + payload)
        length = int.from_bytes(recv_exact(s, 4), "little")
        return json.loads(recv_exact(s, length).decode("utf-8"))


def discover_methods():
    res = ipc_call("list-methods")
    methods = res.get("methods", []) if isinstance(res, dict) else (res if isinstance(res, list) else [])
    get_m = next((m for m in methods if "keyboard" in m and ("get" in m or "state" in m)), None)
    set_m = next((m for m in methods if "keyboard" in m and "set" in m), None)
    return get_m, set_m


def parse_layout(resp):
    if not isinstance(resp, dict):
        return 0, "US", "English (US)"
    idx = resp.get("layout-index", resp.get("layout_index", resp.get("index", 0)))
    name = str(resp.get("layout", resp.get("current-layout", resp.get("name", "")))).lower()
    if "persian" in name or "ir" in name or "fa" in name or idx == 1:
        return 1, "IR", "Persian (Windows)"
    return 0, "US", "English (US)"


def get_state(get_m):
    if not get_m:
        return 0, "US", "English (US)"
    return parse_layout(ipc_call(get_m))


def toggle_layout():
    get_m, set_m = discover_methods()
    idx, _, _ = get_state(get_m)
    nxt = 1 if idx == 0 else 0
    if set_m:
        # Try common Wayfire IPC key names for layout index
        for key in ("layout-index", "index", "layout"):
            r = ipc_call(set_m, {key: nxt})
            if isinstance(r, dict) and r.get("result") == "ok":
                break


def watch():
    get_m, _ = discover_methods()
    last = None
    while True:
        try:
            if not get_m:
                get_m, _ = discover_methods()
            idx, short, full = get_state(get_m)
            out = json.dumps({
                "text": f"󰌌  {short}",
                "tooltip": f"Keyboard: {full}\nClick or Super+Space to switch",
                "class": short.lower(),
            })
            if out != last:
                print(out, flush=True)
                last = out
        except Exception:
            pass
        time.sleep(0.25)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "toggle":
        toggle_layout()
    else:
        watch()
