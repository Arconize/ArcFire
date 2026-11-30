#!/usr/bin/env python3
import glob
import json
import os
import socket
import subprocess


def wf_ipc(method, data=None):
    sock_path = os.environ.get("WAYFIRE_SOCKET")
    if not sock_path or not os.path.exists(sock_path):
        runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        matches = sorted(glob.glob(os.path.join(runtime, "wayfire-*.socket")))
        sock_path = matches[-1] if matches else None
    if not sock_path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(sock_path)
            payload = json.dumps({"method": method, "data": data or {}}).encode("utf-8")
            s.sendall(len(payload).to_bytes(4, "little") + payload)
            hdr = s.recv(4)
            if len(hdr) < 4:
                return None
            size = int.from_bytes(hdr, "little")
            buf = bytearray()
            while len(buf) < size:
                chunk = s.recv(size - len(buf))
                if not chunk:
                    break
                buf.extend(chunk)
            return json.loads(buf.decode("utf-8"))
    except Exception:
        return None


def open_at_cursor():
    sw, sh = 1920, 1080
    outputs = wf_ipc("window-rules/list-outputs")
    if isinstance(outputs, list) and outputs:
        g = outputs[0].get("geometry") or {}
        sw, sh = g.get("width", 1920), g.get("height", 1080)

    cx, cy = sw // 2, sh // 2
    res = wf_ipc("list-methods")
    methods = res.get("methods", []) if isinstance(res, dict) else (res if isinstance(res, list) else [])
    cursor_m = next((m for m in methods if "cursor" in m and "position" in m), "window-rules/get-cursor-position")
    cur = wf_ipc(cursor_m)
    if isinstance(cur, dict):
        pos = cur.get("pos", cur)
        if isinstance(pos.get("x"), (int, float)) and isinstance(pos.get("y"), (int, float)):
            cx, cy = int(pos["x"]), int(pos["y"])

    # Keep menu cleanly inside screen bounds (42px top bar offset)
    px = max(8, min(sw - 270, cx))
    py = max(6, min(sh - 430, cy - 42))

    # Close any open popup, show click-outside backdrop, then open menu right at cursor
    subprocess.run(
        [os.path.expanduser("~/.config/eww/scripts/popup.sh"), "close"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(["eww", "open", "popup_backdrop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(
        ["eww", "open", "md3_desktop_menu", "--anchor", "top left", "--pos", f"{px}x{py}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    open_at_cursor()
