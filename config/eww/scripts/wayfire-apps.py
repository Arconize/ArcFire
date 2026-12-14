#!/usr/bin/env python3
import configparser
import glob
import json
import os
import socket
import subprocess
import sys
import time
import fcntl

# --- Customize your Pinned Favorite Apps here ---
PINNED_APPS = [
    {
        "app_id": "kitty",
        "name": "Terminal",
        "cmd": "$HOME/.config/wayfire/scripts/workspace-utils.sh term",
        "icon_hint": "utilities-terminal",
    },
    {
        "app_id": "helium",
        "name": "Browser",
        "cmd": "$HOME/.config/wayfire/scripts/workspace-utils.sh browser",
        "icon_hint": "helium-browser",
    },
    {
        "app_id": "org.gnome.nautilus",
        "name": "Files",
        "cmd": "$HOME/.config/wayfire/scripts/workspace-utils.sh files",
        "icon_hint": "system-file-manager",
    },
    {
        "app_id": "code",
        "name": "VS Code",
        "cmd": "code",
        "icon_hint": "visual-studio-code",
    },
]

HOVER_FILE = "/tmp/md3-dock-hover"
DAEMON_LOCK = "/tmp/md3-dock-daemon.lock"
CMD_LOCK = "/tmp/md3-dock-cmd.lock"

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
    "scalable/apps", "apps/scalable", "64x64/apps", "apps/64",
    "48x48/apps", "apps/48", "128x128/apps", "256x256/apps",
    "scalable/categories", "scalable/places", "48x48/places", "64x64/places",
]


def detect_gtk_icon_theme():
    cfg = os.path.expanduser("~/.config/gtk-3.0/settings.ini")
    if os.path.exists(cfg):
        try:
            cp = configparser.ConfigParser()
            cp.read(cfg)
            return cp.get("Settings", "gtk-icon-theme-name", fallback="").strip()
        except Exception:
            pass
    return ""


def build_desktop_index():
    index = {}
    for d in DESKTOP_DIRS:
        if not os.path.isdir(d):
            continue
        for fname in os.listdir(d):
            if not fname.endswith(".desktop"):
                continue
            icon, wmclass, exec_bin = "", "", ""
            try:
                with open(os.path.join(d, fname), "r", encoding="utf-8", errors="ignore") as f:
                    in_main = False
                    for line in f:
                        line = line.strip()
                        if line.startswith("["):
                            in_main = (line == "[Desktop Entry]")
                            continue
                        if not in_main:
                            continue
                        if line.startswith("Icon=") and not icon:
                            icon = line.split("=", 1)[1].strip()
                        elif line.startswith("StartupWMClass="):
                            wmclass = line.split("=", 1)[1].strip().lower()
                        elif line.startswith("Exec=") and not exec_bin:
                            raw = line.split("=", 1)[1].strip().split()
                            if raw:
                                exec_bin = os.path.basename(raw[0].strip("\"'")).lower()
            except Exception:
                continue
            if not icon:
                continue
            stem = fname[:-8].lower()
            keys = {stem, stem.split(".")[-1]}
            if wmclass:
                keys.update({wmclass, wmclass.split(".")[-1]})
            if exec_bin:
                keys.add(exec_bin)
            for k in keys:
                if k and k not in index:
                    index[k] = icon
    return index


def build_theme_list():
    themes = []
    for t in [detect_gtk_icon_theme(), "Papirus-Dark", "Papirus", "Colloid-Dark", "Tela-dark", "Breeze-Dark", "Adwaita", "hicolor"]:
        if t and t not in themes:
            themes.append(t)
    return themes


DESKTOP_INDEX = build_desktop_index()
THEMES = build_theme_list()
ICON_CACHE = {}


def find_icon_file(name):
    if not name:
        return ""
    if name in ICON_CACHE:
        return ICON_CACHE[name]
    if os.path.isabs(name) and os.path.isfile(name):
        ICON_CACHE[name] = name
        return name

    candidates = [name, name.lower()]
    if "." in name:
        candidates.append(name.split(".")[-1].lower())

    for theme in THEMES:
        for base in ICON_BASE_DIRS:
            tdir = os.path.join(base, theme)
            if not os.path.isdir(tdir):
                continue
            for sub in ICON_SUBDIRS:
                sdir = os.path.join(tdir, sub)
                if not os.path.isdir(sdir):
                    continue
                for cand in candidates:
                    for ext in (".svg", ".png", ".xpm"):
                        p = os.path.join(sdir, cand + ext)
                        if os.path.isfile(p):
                            ICON_CACHE[name] = p
                            return p

    for cand in candidates:
        for ext in (".svg", ".png", ".xpm", ""):
            p = os.path.join("/usr/share/pixmaps", cand + ext)
            if os.path.isfile(p):
                ICON_CACHE[name] = p
                return p

    ICON_CACHE[name] = ""
    return ""


def resolve_app_icon(app_id, hint=""):
    key = (app_id or "").lower().strip()
    short = key.split(".")[-1] if "." in key else key
    for lookup in (
        DESKTOP_INDEX.get(key, ""),
        DESKTOP_INDEX.get(short, ""),
        key,
        short,
        hint,
        "application-x-executable",
    ):
        if lookup:
            found = find_icon_file(lookup)
            if found:
                return found
    return ""


# --- Wayfire IPC Helpers ---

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


def ipc_send(sock, method, data=None):
    payload = json.dumps({"method": method, "data": data or {}}).encode("utf-8")
    sock.sendall(len(payload).to_bytes(4, "little") + payload)


def ipc_recv(sock):
    length = int.from_bytes(recv_exact(sock, 4), "little")
    return json.loads(recv_exact(sock, length).decode("utf-8"))


def ipc_call(method, data=None):
    path = find_socket()
    if not path:
        return None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(2.0)
        s.connect(path)
        ipc_send(s, method, data)
        return ipc_recv(s)


def get_screen_metrics():
    outputs = ipc_call("window-rules/list-outputs")
    if isinstance(outputs, list) and outputs:
        o = outputs[0]
        g = o.get("geometry") or {}
        wa = o.get("workarea") or g
        sw = g.get("width", 1920)
        sh = g.get("height", 1080)
        wh = wa.get("height", sh)
        return sw, sh, wh
    return 1920, 1080, 1080


def get_toplevel_views():
    views = ipc_call("window-rules/list-views")
    if not isinstance(views, list):
        return []
    return [
        v for v in views
        if v.get("mapped", False) and (v.get("role") or v.get("type")) == "toplevel"
    ]


def is_dock_blocked(views, item_count):
    sw, sh, wh = get_screen_metrics()
    dock_w = min(sw - 60, max(440, item_count * 58 + 200))
    dx1 = (sw - dock_w) / 2.0
    dx2 = (sw + dock_w) / 2.0
    # Use the smaller of screen height / workarea height so maximized windows always match
    dy1 = min(sh, wh) - 94

    for v in views:
        if v.get("minimized", False):
            continue
        g = v.get("geometry") or {}
        vx = g.get("x", 0)
        vy = g.get("y", 0)
        vw = g.get("width", 0)
        vh = g.get("height", 0)
        vx2 = vx + vw
        vy2 = vy + vh

        # Ignore windows on other workspaces (outside current viewport)
        if vx2 <= 4 or vx >= sw - 4 or vy2 <= 4 or vy >= sh - 4:
            continue

        if v.get("fullscreen", False):
            return True
        if v.get("tiled-edges", 0) == 15:
            return True
        if vw >= sw * 0.92 and vh >= wh * 0.85:
            return True
        if vx < dx2 and vx2 > dx1 and vy2 > dy1:
            return True

    return False


def build_dock_items(views):
    items = []
    matched_ids = set()

    for pin in PINNED_APPS:
        pid = pin["app_id"].lower()
        matching = [v for v in views if pid in (v.get("app-id") or "").lower()]
        if matching:
            chosen = next((v for v in matching if v.get("activated")), matching[0])
            for m in matching:
                matched_ids.add(m["id"])
            title = chosen.get("title") or pin["name"]
            items.append({
                "id": chosen["id"],
                "name": pin["name"],
                "tooltip": f"{title[:50]} (Left: Focus · Right: New · Middle: Close)",
                "cmd": pin["cmd"],
                "icon_path": resolve_app_icon(chosen.get("app-id") or pin["app_id"], pin["icon_hint"]),
                "fallback": "󰖯",
                "running": True,
                "active": any(m.get("activated", False) for m in matching),
                "minimized": all(m.get("minimized", False) for m in matching),
            })
        else:
            items.append({
                "id": 0,
                "name": pin["name"],
                "tooltip": pin["name"],
                "cmd": pin["cmd"],
                "icon_path": resolve_app_icon(pin["app_id"], pin["icon_hint"]),
                "fallback": "󰖯",
                "running": False,
                "active": False,
                "minimized": False,
            })

    unpinned = sorted([v for v in views if v["id"] not in matched_ids], key=lambda v: v["id"])
    for v in unpinned:
        app_id = v.get("app-id") or ""
        title = v.get("title") or app_id or "Window"
        items.append({
            "id": v["id"],
            "name": app_id or title,
            "tooltip": f"{title[:55]} (Left: Focus · Middle: Close)",
            "cmd": "",
            "icon_path": resolve_app_icon(app_id),
            "fallback": "󰖯",
            "running": True,
            "active": bool(v.get("activated", False)),
            "minimized": bool(v.get("minimized", False)),
        })
    return items


def is_eww_dock_open():
    r = subprocess.run(["eww", "active-windows"], capture_output=True, text=True)
    return "md3_dock" in r.stdout


def set_dock_open(should_open):
    with open(CMD_LOCK, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        r = subprocess.run(["eww", "active-windows"], capture_output=True, text=True)
        active = {line.split(":")[-1].strip() for line in r.stdout.splitlines()}
        currently_open = "md3_dock" in active
        if should_open and not currently_open:
            subprocess.run(["eww", "open", "md3_dock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif not should_open and currently_open:
            subprocess.run(["eww", "close", "md3_dock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def clear_hover():
    try:
        os.remove(HOVER_FILE)
    except FileNotFoundError:
        pass


def daemon_loop():
    # Kernel lock guarantees ONLY ONE dock daemon can ever run at a time
    lock_fd = open(DAEMON_LOCK, "w")
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(0)

    clear_hover()
    last_json = None
    prev_blocked = None

    def sync():
        nonlocal last_json, prev_blocked
        views = get_toplevel_views()
        items = build_dock_items(views)
        cur_json = json.dumps(items, ensure_ascii=False)
        if cur_json != last_json:
            subprocess.run(["eww", "update", f"dock_items={cur_json}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            last_json = cur_json

        blocked = is_dock_blocked(views, len(items))
        # If a window JUST became maximized or moved over the dock, cancel stale hover and hide immediately
        if blocked and prev_blocked is False:
            clear_hover()
        prev_blocked = blocked

        hovering = os.path.exists(HOVER_FILE)
        set_dock_open((not blocked) or hovering)

    while True:
        try:
            path = find_socket()
            if not path:
                time.sleep(1.0)
                continue
            sync()
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.45)  # Also smoothly catches live window drags
                s.connect(path)
                ipc_send(s, "window-rules/events/watch", {})
                ipc_recv(s)
                while True:
                    try:
                        ipc_recv(s)
                    except socket.timeout:
                        pass
                    sync()
        except Exception:
            time.sleep(0.8)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "daemon"
    if cmd == "daemon":
        daemon_loop()
    elif cmd == "debug":
        v = get_toplevel_views()
        items = build_dock_items(v)
        print("Screen (sw, sh, wh):", get_screen_metrics())
        print("Blocked:", is_dock_blocked(v, len(items)))
        print("Hover file exists:", os.path.exists(HOVER_FILE))
        print("Dock currently open:", is_eww_dock_open())
        for w in v:
            print("  VIEW:", w.get("app-id"), "geom:", w.get("geometry"), "tiled:", w.get("tiled-edges"), "fs:", w.get("fullscreen"), "min:", w.get("minimized"))
    elif cmd == "hover-enter":
        open(HOVER_FILE, "w").close()
        set_dock_open(True)
    elif cmd == "hover-leave":
        clear_hover()
        views = get_toplevel_views()
        if is_dock_blocked(views, len(views) + len(PINNED_APPS)):
            set_dock_open(False)
    elif cmd == "click" and len(sys.argv) > 2:
        vid = int(sys.argv[2])
        launch_cmd = sys.argv[3] if len(sys.argv) > 3 else ""
        if vid > 0:
            ipc_call("window-rules/focus-view", {"id": vid})
        elif launch_cmd:
            subprocess.Popen(["bash", "-c", launch_cmd], start_new_session=True)
    elif cmd == "launch" and len(sys.argv) > 2 and sys.argv[2]:
        subprocess.Popen(["bash", "-c", sys.argv[2]], start_new_session=True)
    elif cmd == "close" and len(sys.argv) > 2:
        vid = int(sys.argv[2])
        if vid > 0:
            ipc_call("window-rules/close-view", {"id": vid})
