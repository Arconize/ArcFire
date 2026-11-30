#!/usr/bin/env python3
# Load libgtk4-layer-shell before libwayland-client (required by gtk4-layer-shell in Python)
from ctypes import CDLL
CDLL("libgtk4-layer-shell.so")

import datetime
import fcntl
import json
import math
import os
import subprocess
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell as LayerShell

HOME = os.path.expanduser("~")
STATE_FILE = os.path.join(HOME, ".cache/wayfire-widget-pos.json")
LOCK_FILE = "/tmp/md3-desktop-layer.lock"
WEATHER_SH = os.path.join(HOME, ".config/eww/scripts/weather.sh")
PROXY_STATE = os.path.join(HOME, ".cache/wayfire-proxy/state")
DESKTOP_CTX = os.path.join(HOME, ".config/eww/scripts/desktop-ctx.py")
POPUP_SH = os.path.join(HOME, ".config/eww/scripts/popup.sh")
CC_PY = os.path.join(HOME, ".config/eww/scripts/control-center.py")
SETTINGS_PY = os.path.join(HOME, ".config/wayfire/scripts/wayfire-settings.py")

DEFAULT_STATE = {
    "draggable": False,
    "widgets": {
        "clock":   {"x": 42, "y": 22},
        "weather": {"x": 24, "y": 265},
        "quick":   {"x": 24, "y": 405},
    },
}

CSS = b"""
window.desktop-layer {
    background-color: rgba(0, 0, 0, 0.002);
}

.md3-card {
    background-color: rgba(29, 27, 32, 0.62);
    border: 1px solid rgba(208, 188, 255, 0.20);
    border-radius: 24px;
    padding: 16px 18px;
    color: #e6e0e9;
}

.md3-clock-box {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 24px;
    padding: 4px;
}
.draggable-active {
    border: 1px dashed rgba(208, 188, 255, 0.65);
}
.clock-date-pill {
    background-color: rgba(29, 27, 32, 0.80);
    border: 1px solid rgba(208, 188, 255, 0.22);
    border-radius: 999px;
    padding: 5px 16px;
    font-family: "Roboto", sans-serif;
    font-size: 13px;
    font-weight: 600;
    color: #eaddff;
}
.w-icon {
    font-family: "JetBrainsMono Nerd Font";
    font-size: 38px;
    color: #efb8c8;
}
.w-temp {
    font-family: "Roboto", sans-serif;
    font-size: 26px;
    font-weight: 700;
    color: #e6e0e9;
}
.w-desc {
    font-family: "Roboto", sans-serif;
    font-size: 13px;
    color: #d0bcff;
}
.w-meta {
    font-family: "Roboto", "JetBrainsMono Nerd Font", sans-serif;
    font-size: 12px;
    color: #cac4d0;
    margin-top: 4px;
}
.md3-quick-card {
    background-color: rgba(29, 27, 32, 0.80);
    border: 1px solid rgba(208, 188, 255, 0.18);
    border-radius: 22px;
    padding: 10px 12px;
}
.md3-chip {
    background-color: rgba(79, 55, 139, 0.72);
    color: #eaddff;
    border: none;
    border-radius: 999px;
    padding: 7px 14px;
    font-family: "Roboto", "JetBrainsMono Nerd Font", sans-serif;
    font-size: 12px;
    font-weight: 600;
}
.md3-chip:hover {
    background-color: #6750a4;
}
.md3-chip-muted {
    background-color: rgba(43, 41, 48, 0.88);
    color: #cac4d0;
}
"""


def load_state():
    st = json.loads(json.dumps(DEFAULT_STATE))
    if os.path.exists(STATE_FILE):
        try:
            raw = json.load(open(STATE_FILE, "r", encoding="utf-8"))
            st["draggable"] = bool(raw.get("draggable", False))
            for k in ("clock", "weather", "quick"):
                if isinstance(raw.get("widgets", {}).get(k), dict):
                    st["widgets"][k]["x"] = int(raw["widgets"][k].get("x", st["widgets"][k]["x"]))
                    st["widgets"][k]["y"] = int(raw["widgets"][k].get("y", st["widgets"][k]["y"]))
        except Exception:
            pass
    return st


def save_state(st):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f)


def run_bg(cmd):
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


class DesktopLayerApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.wayfire.desktoplayer")
        self.state = load_state()
        self.last_mtime = os.path.getmtime(STATE_FILE) if os.path.exists(STATE_FILE) else 0
        self.cards = {}
        self.drag_active = None

    def do_activate(self):
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        win = Gtk.ApplicationWindow(application=self)
        win.add_css_class("desktop-layer")
        self.win = win

        # Pin cleanly to Wayland BOTTOM layer (above awww wallpaper, below all apps)
        LayerShell.init_for_window(win)
        LayerShell.set_layer(win, LayerShell.Layer.BOTTOM)
        LayerShell.set_namespace(win, "wayfire-desktop")
        LayerShell.set_exclusive_zone(win, 0)
        LayerShell.set_keyboard_mode(win, LayerShell.KeyboardMode.NONE)
        for edge in (LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM, LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT):
            LayerShell.set_anchor(win, edge, True)

        self.fixed = Gtk.Fixed()
        win.set_child(self.fixed)

        # --- 1. Material You Scalloped Analog Clock Widget ---
        clock_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        clock_box.add_css_class("md3-clock-box")
        clock_box.set_size_request(210, 232)

        self.clock_area = Gtk.DrawingArea()
        self.clock_area.set_content_width(194)
        self.clock_area.set_content_height(194)
        self.clock_area.set_halign(Gtk.Align.CENTER)
        self.clock_area.set_draw_func(self.draw_clock)
        clock_box.append(self.clock_area)

        self.lbl_date = Gtk.Label(label=datetime.datetime.now().strftime("%A, %d %b"))
        self.lbl_date.add_css_class("clock-date-pill")
        self.lbl_date.set_halign(Gtk.Align.CENTER)
        clock_box.append(self.lbl_date)

        # --- 2. Weather Card Widget ---
        weather_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        weather_box.add_css_class("md3-card")
        weather_box.set_size_request(280, -1)

        w_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.lbl_w_icon = Gtk.Label(label="󰖐")
        self.lbl_w_icon.add_css_class("w-icon")
        w_top.append(self.lbl_w_icon)

        w_right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        w_right.set_valign(Gtk.Align.CENTER)
        self.lbl_w_temp = Gtk.Label(label="--°C", xalign=0)
        self.lbl_w_temp.add_css_class("w-temp")
        self.lbl_w_desc = Gtk.Label(label="Loading...", xalign=0)
        self.lbl_w_desc.add_css_class("w-desc")
        w_right.append(self.lbl_w_temp)
        w_right.append(self.lbl_w_desc)
        w_top.append(w_right)
        weather_box.append(w_top)

        self.lbl_w_meta = Gtk.Label(label="󰍎 Weather", xalign=0)
        self.lbl_w_meta.add_css_class("w-meta")
        weather_box.append(self.lbl_w_meta)

        # --- 3. Quick Settings & Proxy Chips Widget ---
        quick_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        quick_box.set_homogeneous(True)
        quick_box.add_css_class("md3-quick-card")
        quick_box.set_size_request(280, -1)

        btn_set = Gtk.Button(label="󰒓  Settings")
        btn_set.add_css_class("md3-chip")
        btn_set.connect("clicked", lambda *_: run_bg([SETTINGS_PY]))

        self.btn_proxy = Gtk.Button(label="󰒄  OFF")
        self.btn_proxy.add_css_class("md3-chip")
        self.btn_proxy.add_css_class("md3-chip-muted")
        self.btn_proxy.connect("clicked", lambda *_: run_bg([CC_PY, "open-page", "proxy"]))

        quick_box.append(btn_set)
        quick_box.append(self.btn_proxy)

        self.cards = {"clock": clock_box, "weather": weather_box, "quick": quick_box}
        for key, widget in self.cards.items():
            pos = self.state["widgets"][key]
            self.fixed.put(widget, pos["x"], pos["y"])

        self.update_draggable_style()

        # --- REAL 144FPS DRAG-AND-DROP (Attached to static Fixed canvas -> zero jitter!) ---
        drag = Gtk.GestureDrag.new()
        drag.set_button(1)
        drag.connect("drag-begin", self.on_drag_begin)
        drag.connect("drag-update", self.on_drag_update)
        drag.connect("drag-end", self.on_drag_end)
        self.fixed.add_controller(drag)

        # --- RELIABLE DESKTOP RIGHT-CLICK MENU & CLICK-TO-CLOSE POPUPS ---
        click = Gtk.GestureClick.new()
        click.set_button(0)
        click.connect("pressed", self.on_desktop_click)
        self.fixed.add_controller(click)

        # Timers
        GLib.timeout_add(1000, self.tick_clock)
        GLib.timeout_add(500, self.watch_state_file)
        GLib.timeout_add(5000, self.tick_proxy)
        GLib.timeout_add_seconds(900, self.tick_weather)
        self.tick_proxy()
        self.tick_weather()

        win.present()

    def card_at(self, x, y):
        for key, card in reversed(list(self.cards.items())):
            ok, rect = card.compute_bounds(self.fixed)
            if ok and rect.origin.x <= x <= rect.origin.x + rect.size.width and rect.origin.y <= y <= rect.origin.y + rect.size.height:
                return key, card
        return None, None

    def update_draggable_style(self):
        on = self.state["draggable"]
        for card in self.cards.values():
            if on:
                card.add_css_class("draggable-active")
                card.set_cursor_from_name("grab")
            else:
                card.remove_css_class("draggable-active")
                card.set_cursor_from_name(None)

    def on_drag_begin(self, _gest, sx, sy):
        if not self.state["draggable"]:
            return
        key, card = self.card_at(sx, sy)
        if not card:
            return
        self.drag_active = {
            "key": key,
            "card": card,
            "ox": self.state["widgets"][key]["x"],
            "oy": self.state["widgets"][key]["y"],
        }
        card.set_cursor_from_name("grabbing")

    def on_drag_update(self, _gest, dx, dy):
        if not self.drag_active:
            return
        key = self.drag_active["key"]
        card = self.drag_active["card"]
        nx = max(8, int(self.drag_active["ox"] + dx))
        ny = max(8, int(self.drag_active["oy"] + dy))
        self.state["widgets"][key]["x"] = nx
        self.state["widgets"][key]["y"] = ny
        self.fixed.move(card, nx, ny)

    def on_drag_end(self, _gest, _dx, _dy):
        if not self.drag_active:
            return
        self.drag_active["card"].set_cursor_from_name("grab")
        self.drag_active = None
        save_state(self.state)
        self.last_mtime = os.path.getmtime(STATE_FILE) if os.path.exists(STATE_FILE) else 0

    def on_desktop_click(self, gest, _n, x, y):
        btn = gest.get_current_button()
        key, _ = self.card_at(x, y)
        if btn == 3 and key is None:
            # Right-click on blank wallpaper -> open Material Desktop Context Menu at cursor!
            run_bg([DESKTOP_CTX])
        elif btn == 1 and key is None:
            # Left-click on blank wallpaper -> close any open popup
            run_bg([POPUP_SH, "close"])

    def watch_state_file(self):
        # Picks up Draggable ON/OFF or Reset Position clicks from Wayfire Settings live!
        if self.drag_active is None and os.path.exists(STATE_FILE):
            mt = os.path.getmtime(STATE_FILE)
            if mt != self.last_mtime:
                self.last_mtime = mt
                self.state = load_state()
                self.update_draggable_style()
                for key, card in self.cards.items():
                    p = self.state["widgets"][key]
                    self.fixed.move(card, p["x"], p["y"])
        return True

    def tick_clock(self):
        self.clock_area.queue_draw()
        self.lbl_date.set_text(datetime.datetime.now().strftime("%A, %d %b"))
        return True

    def tick_proxy(self):
        st = open(PROXY_STATE).read().strip() if os.path.exists(PROXY_STATE) else "OFF"
        short = "ON" if st != "OFF" else "OFF"
        self.btn_proxy.set_label(f"󰒄  {short}")
        return True

    def tick_weather(self):
        def worker():
            try:
                r = subprocess.run([WEATHER_SH], capture_output=True, text=True, timeout=8)
                d = json.loads(r.stdout.strip())
                GLib.idle_add(self._apply_weather, d)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()
        return True

    def _apply_weather(self, d):
        self.lbl_w_icon.set_text(d.get("icon", "󰖐"))
        self.lbl_w_temp.set_text(d.get("temp", "--°C"))
        self.lbl_w_desc.set_text(d.get("desc", ""))
        self.lbl_w_meta.set_text(f"󰍎 {d.get('city', '')}   ·   {d.get('humidity', '')}  {d.get('feels', '')}")

    def draw_clock(self, _area, cr, w, h):
        cx, cy = w / 2.0, h / 2.0
        scale = min(w, h) / 200.0
        cr.save()
        cr.translate(cx, cy)
        cr.scale(scale, scale)

        # Material You 12-lobe scalloped silhouette
        steps = 180
        for i in range(steps):
            a = 2 * math.pi * i / steps
            r = 84.0 + 5.5 * math.cos(12 * a)
            x, y = r * math.cos(a), r * math.sin(a)
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.close_path()
        cr.set_source_rgba(29 / 255, 27 / 255, 32 / 255, 0.84)
        cr.fill_preserve()
        cr.set_source_rgba(208 / 255, 188 / 255, 255 / 255, 0.34)
        cr.set_line_width(2.2)
        cr.stroke()

        # Inner subtle dial
        cr.arc(0, 0, 76, 0, 2 * math.pi)
        cr.set_source_rgba(43 / 255, 41 / 255, 48 / 255, 0.42)
        cr.fill()

        # 12 Hour dots
        for i in range(12):
            ang = math.radians(i * 30 - 90)
            tx, ty = 70 * math.cos(ang), 70 * math.sin(ang)
            cr.arc(tx, ty, 2.6 if i % 3 == 0 else 1.5, 0, 2 * math.pi)
            if i % 3 == 0:
                cr.set_source_rgb(208 / 255, 188 / 255, 255 / 255)
            else:
                cr.set_source_rgb(147 / 255, 143 / 255, 153 / 255)
            cr.fill()

        now = datetime.datetime.now()
        h_ang = math.radians(((now.hour % 12) + now.minute / 60.0) * 30 - 90)
        m_ang = math.radians((now.minute + now.second / 60.0) * 6 - 90)
        s_ang = math.radians(now.second * 6 - 90)

        cr.set_line_cap(1)  # CAIRO_LINE_CAP_ROUND

        # Hour hand
        cr.set_source_rgb(208 / 255, 188 / 255, 255 / 255)
        cr.set_line_width(10)
        cr.move_to(0, 0)
        cr.line_to(44 * math.cos(h_ang), 44 * math.sin(h_ang))
        cr.stroke()

        # Minute hand
        cr.set_source_rgb(234 / 255, 221 / 255, 255 / 255)
        cr.set_line_width(6.5)
        cr.move_to(0, 0)
        cr.line_to(62 * math.cos(m_ang), 62 * math.sin(m_ang))
        cr.stroke()

        # Second hand
        cr.set_source_rgb(239 / 255, 184 / 255, 200 / 255)
        cr.set_line_width(2.2)
        cr.move_to(0, 0)
        cr.line_to(68 * math.cos(s_ang), 68 * math.sin(s_ang))
        cr.stroke()

        # Center pin
        cr.arc(0, 0, 6, 0, 2 * math.pi)
        cr.set_source_rgb(79 / 255, 55 / 255, 139 / 255)
        cr.fill_preserve()
        cr.set_source_rgb(234 / 255, 221 / 255, 255 / 255)
        cr.set_line_width(2)
        cr.stroke()

        cr.restore()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "status":
        print(json.dumps(load_state()))
    elif cmd == "set-draggable" and len(sys.argv) > 2:
        st = load_state()
        st["draggable"] = sys.argv[2].lower() in ("1", "true", "yes", "on")
        save_state(st)
    elif cmd == "reset":
        st = load_state()
        st["widgets"] = json.loads(json.dumps(DEFAULT_STATE["widgets"]))
        save_state(st)
    else:
        # Single-instance kernel lock (never duplicates!)
        lf = open(LOCK_FILE, "w")
        try:
            fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit(0)
        DesktopLayerApp().run(None)
