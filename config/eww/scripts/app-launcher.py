#!/usr/bin/env python3
import configparser
import json
import os
import re
import shlex
import subprocess
import sys
import time
import glob
import socket

CACHE_FILE = "/tmp/md3-apps-cache.json"
CACHE_TTL = 300  # Rebuild app cache every 5 minutes
MAX_RESULTS = 30

DESKTOP_DIRS = [
    os.path.expanduser("~/.local/share/applications"),
    "/usr/local/share/applications",
    "/usr/share/applications",
    os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
    "/var/lib/flatpak/exports/share/applications",
]

ICON_BASE_DIRS = [
    os.path.expanduser("~/.local/share/icons"),
    os.path.expanduser("~/.icons"),
    "/usr/local/share/icons",
    "/usr/share/icons",
    os.path.expanduser("~/.local/share/flatpak/exports/share/icons"),
    "/var/lib/flatpak/exports/share/icons",
]

ICON_SUBDIRS = [
    "scalable/apps", "apps/scalable", "256x256/apps", "128x128/apps",
    "64x64/apps", "apps/64", "48x48/apps", "apps/48", "32x32/apps",
    "16x16/apps", "scalable/categories", "scalable/places", "48x48/places",
]

FIELD_CODE_RE = re.compile(r"%[fFuUdDnNickvm]")


def detect_gtk_theme():
    cfg = os.path.expanduser("~/.config/gtk-3.0/settings.ini")
    if os.path.exists(cfg):
        try:
            cp = configparser.ConfigParser()
            cp.read(cfg)
            return cp.get("Settings", "gtk-icon-theme-name", fallback="").strip()
        except Exception:
            pass
    return ""


def get_themes():
    out = []
    for t in [detect_gtk_theme(), "Papirus-Dark", "Papirus", "Colloid-Dark", "Tela-dark", "Breeze-Dark", "Adwaita", "hicolor"]:
        if t and t not in out:
            out.append(t)
    return out


THEMES = get_themes()
ICON_CACHE = {}


def find_icon(name):
    if not name:
        return ""
    if name in ICON_CACHE:
        return ICON_CACHE[name]
    if os.path.isabs(name) and os.path.isfile(name):
        ICON_CACHE[name] = name
        return name

    cands = [name, name.lower()]
    if "." in name:
        cands.append(name.split(".")[-1].lower())

    for theme in THEMES:
        for base in ICON_BASE_DIRS:
            tdir = os.path.join(base, theme)
            if not os.path.isdir(tdir):
                continue
            for sub in ICON_SUBDIRS:
                sdir = os.path.join(tdir, sub)
                if not os.path.isdir(sdir):
                    continue
                for c in cands:
                    for ext in (".svg", ".png", ".xpm"):
                        p = os.path.join(sdir, c + ext)
                        if os.path.isfile(p):
                            ICON_CACHE[name] = p
                            return p

    for c in cands:
        for ext in (".svg", ".png", ".xpm", ""):
            p = os.path.join("/usr/share/pixmaps", c + ext)
            if os.path.isfile(p):
                ICON_CACHE[name] = p
                return p

    ICON_CACHE[name] = ""
    return ""


def scan_apps():
    apps = {}
    for d in DESKTOP_DIRS:
        if not os.path.isdir(d):
            continue
        for root, _, files in os.walk(d, followlinks=True):
            for fname in files:
                if not fname.endswith(".desktop"):
                    continue
                fpath = os.path.join(root, fname)
                rel_id = os.path.relpath(fpath, d)
                if rel_id in apps:
                    continue

                name, comment, exec_cmd, icon, keywords, work_dir = "", "", "", "", "", ""
                no_display, hidden, is_term = False, False, False
                entry_type = ""
                try:
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        in_main = False
                        for line in f:
                            line = line.strip()
                            if line.startswith("["):
                                in_main = (line == "[Desktop Entry]")
                                continue
                            if not in_main or "=" not in line:
                                continue
                            k, v = line.split("=", 1)
                            k, v = k.strip(), v.strip()
                            if k == "Type":
                                entry_type = v
                            elif k == "Name" and not name:
                                name = v
                            elif k in ("GenericName", "Comment") and not comment:
                                comment = v
                            elif k == "Exec" and not exec_cmd:
                                exec_cmd = v
                            elif k == "Icon" and not icon:
                                icon = v
                            elif k == "Path" and not work_dir:
                                work_dir = v
                            elif k == "Keywords":
                                keywords = v
                            elif k == "NoDisplay" and v.lower() == "true":
                                no_display = True
                            elif k == "Hidden" and v.lower() == "true":
                                hidden = True
                            elif k == "Terminal" and v.lower() == "true":
                                is_term = True
                except Exception:
                    continue

                if entry_type != "Application" or no_display or hidden or not name or not exec_cmd:
                    continue

                clean_cmd = FIELD_CODE_RE.sub("", exec_cmd).strip()
                is_wine = "wine" in rel_id.lower() or "wine" in clean_cmd.lower()
                apps[rel_id] = {
                    "id": rel_id,
                    "name": name,
                    "desc": (comment or ("Wine Application" if is_wine else ""))[:44],
                    "cmd": clean_cmd,
                    "cwd": work_dir,
                    "terminal": is_term,
                    "icon": find_icon(icon) or find_icon("wine") or find_icon("application-x-executable"),
                    "search": f"{name} {comment} {keywords} {rel_id} {'wine' if is_wine else ''}".lower(),
                }

    result = sorted(apps.values(), key=lambda a: a["name"].lower())
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False)
    except Exception:
        pass
    return result

def load_apps(force=False):
    if not force and os.path.exists(CACHE_FILE):
        if time.time() - os.path.getmtime(CACHE_FILE) < CACHE_TTL:
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return scan_apps()


def filter_apps(query):
    q = (query or "").strip().lower()
    apps = load_apps()
    if not q:
        matches = apps[:MAX_RESULTS]
    else:
        starts = [a for a in apps if a["name"].lower().startswith(q)]
        contains = [a for a in apps if q in a["search"] and a not in starts]
        matches = (starts + contains)[:MAX_RESULTS]
    return [
        {"id": a["id"], "name": a["name"], "desc": a["desc"], "icon": a["icon"]}
        for a in matches
    ]


def push_list(query=""):
    items = filter_apps(query)
    subprocess.run(
        ["eww", "update", f"launcher_apps={json.dumps(items, ensure_ascii=False)}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

def close_launchers():
    subprocess.run(
        [os.path.expanduser("~/.config/eww/scripts/popup.sh"), "close"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def launch_entry(app):
    close_launchers()
    try:
        args = shlex.split(app["cmd"])
    except ValueError:
        args = app["cmd"].split()
    if not args:
        return
    if app.get("terminal"):
        term = os.environ.get("TERMINAL", "foot")
        args = [term, "-e"] + args
    cwd = app.get("cwd") or None
    if cwd and not os.path.isdir(cwd):
        cwd = None
    subprocess.Popen(args, cwd=cwd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    

def launch_by_id(app_id):
    for a in load_apps():
        if a["id"] == app_id:
            launch_entry(a)
            return


def launch_first(query):
    matches = filter_apps(query)
    if matches:
        launch_by_id(matches[0]["id"])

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


def get_drawer_x(popup_w=410):
    # Get screen width to clamp cleanly inside monitor bounds
    sw = 1920
    outputs = wf_ipc("window-rules/list-outputs")
    if isinstance(outputs, list) and outputs:
        sw = (outputs[0].get("geometry") or {}).get("width", 1920)

    # Read exact cursor X on the App Drawer icon via Wayfire IPC
    res = wf_ipc("list-methods")
    methods = res.get("methods", []) if isinstance(res, dict) else (res if isinstance(res, list) else [])
    cursor_m = next((m for m in methods if "cursor" in m and "position" in m), "window-rules/get-cursor-position")

    cur = wf_ipc(cursor_m)
    if isinstance(cur, dict):
        pos = cur.get("pos", cur)
        cx = pos.get("x")
        if isinstance(cx, (int, float)):
            # Align left edge of popup flush with the App Drawer icon
            return max(10, min(sw - popup_w - 10, int(cx) - 38))

    return max(10, int((sw - popup_w) / 2))

def toggle(source="top"):
    target = "md3_launcher_dock" if source == "dock" else "md3_launcher"
    other = "md3_launcher" if source == "dock" else "md3_launcher_dock"

    r = subprocess.run(["eww", "active-windows"], capture_output=True, text=True)
    active = {line.split(":")[-1].strip() for line in r.stdout.splitlines()}

    if target in active:
        # Already open -> close launcher + popup_backdrop
        close_launchers()
    else:
        # 1. Close any other popup that might currently be open
        subprocess.run(
            ["eww", "close", other, "md3_calendar", "md3_wifi", "md3_desktop_menu", "md3_power", "md3_control_center"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # 2. Open the invisible click-outside catcher behind the launcher
        subprocess.run(
            ["eww", "open", "popup_backdrop"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # 3. Load apps & open the launcher on top of the backdrop
        push_list("")
        if target == "md3_launcher_dock":
            px = get_drawer_x(410)
            subprocess.run(
                ["eww", "open", target, "--anchor", "bottom left", "--pos", f"{px}x82"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            subprocess.run(
                ["eww", "open", target],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "toggle"
    if cmd == "toggle":
        toggle(sys.argv[2] if len(sys.argv) > 2 else "top")
    elif cmd == "filter":
        push_list(sys.argv[2] if len(sys.argv) > 2 else "")
    elif cmd == "launch" and len(sys.argv) > 2:
        launch_by_id(sys.argv[2])
    elif cmd == "launch-first":
        launch_first(sys.argv[2] if len(sys.argv) > 2 else "")
    elif cmd == "refresh":
        load_apps(force=True)
        push_list("")
