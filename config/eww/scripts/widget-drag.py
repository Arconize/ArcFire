#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time

STATE_FILE = os.path.expanduser("~/.cache/wayfire-widget-pos.json")
DEFAULT_STATE = {"x": 24, "y": 14, "draggable": False}


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            data = json.load(open(STATE_FILE, "r", encoding="utf-8"))
            return {
                "x": int(data.get("x", 24)),
                "y": int(data.get("y", 14)),
                "draggable": bool(data.get("draggable", False)),
            }
        except Exception:
            pass
    return dict(DEFAULT_STATE)


def save_state(st):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f)


def open_widgets_at(x, y):
    subprocess.run(["eww", "close", "desktop_widgets"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # Try standard Eww px format first, fallback to bare numbers if older Eww build
    r = subprocess.run(
        ["eww", "open", "desktop_widgets", "--anchor", "top left", "--pos", f"{x}pxx{y}px"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        subprocess.run(
            ["eww", "open", "desktop_widgets", "--anchor", "top left", "--pos", f"{x}x{y}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def apply_eww(st, reopen=True):
    val = "true" if st["draggable"] else "false"
    subprocess.run(["eww", "update", f"widget_draggable={val}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if reopen:
        open_widgets_at(st["x"], st["y"])


def run_drag_overlay():
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    st = load_state()
    pos = {"x": st["x"], "y": st["y"]}
    opened_at = time.monotonic()

    CSS = b"""
    window.drag-canvas {
        background-color: rgba(0, 0, 0, 0.16);
    }
    .drag-ghost {
        background-color: rgba(79, 55, 139, 0.42);
        border: 2px dashed #d0bcff;
        border-radius: 24px;
        padding: 18px;
    }
    .drag-ghost-lbl {
        color: #eaddff;
        font-family: "Roboto", "JetBrainsMono Nerd Font", sans-serif;
        font-size: 14px;
        font-weight: 700;
    }
    .drag-ghost-sub {
        color: #cac4d0;
        font-family: "Roboto", sans-serif;
        font-size: 12px;
    }
    """

    class DragApp(Gtk.Application):
        def __init__(self):
            super().__init__(application_id="org.wayfire.widgetdrag")
            self.dropped = False

        def do_activate(self):
            prov = Gtk.CssProvider()
            prov.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

            win = Gtk.ApplicationWindow(application=self, title="Move Desktop Widgets")
            win.add_css_class("drag-canvas")
            win.set_decorated(False)
            win.set_cursor_from_name("grabbing")
            win.maximize()

            fixed = Gtk.Fixed()
            win.set_child(fixed)

            ghost = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            ghost.add_css_class("drag-ghost")
            ghost.set_size_request(280, 410)

            l1 = Gtk.Label(label="󰆾   Move & Left-Click to Drop")
            l1.add_css_class("drag-ghost-lbl")
            l2 = Gtk.Label(label="Right-click or Esc to cancel")
            l2.add_css_class("drag-ghost-sub")
            ghost.append(l1)
            ghost.append(l2)
            fixed.put(ghost, pos["x"], pos["y"])

            def on_motion(_ctrl, mx, my):
                pos["x"] = max(8, int(mx - 140))
                pos["y"] = max(8, int(my - 24))
                fixed.move(ghost, pos["x"], pos["y"])

            def on_release(_gest, _n, mx, my):
                # Ignore accidental double-fire right as the overlay opens
                if time.monotonic() - opened_at < 0.25:
                    return
                btn = _gest.get_current_button()
                if btn == 1:
                    pos["x"] = max(8, int(mx - 140))
                    pos["y"] = max(8, int(my - 24))
                    st["x"], st["y"] = pos["x"], pos["y"]
                    save_state(st)
                    self.dropped = True
                    win.close()
                else:
                    win.close()

            def on_key(_ctrl, keyval, _keycode, _state):
                if keyval == Gdk.KEY_Escape:
                    win.close()
                    return True
                return False

            m = Gtk.EventControllerMotion.new()
            m.connect("motion", on_motion)
            win.add_controller(m)

            c = Gtk.GestureClick.new()
            c.set_button(0)
            c.connect("released", on_release)
            win.add_controller(c)

            k = Gtk.EventControllerKey.new()
            k.connect("key-pressed", on_key)
            win.add_controller(k)

            win.present()

    app = DragApp()
    app.run(None)
    # Apply new Eww position AFTER GTK4 window cleanly closes
    if app.dropped:
        apply_eww(st, reopen=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "restore"
    if cmd == "status":
        print(json.dumps(load_state()))
    elif cmd == "restore":
        apply_eww(load_state(), reopen=True)
    elif cmd == "set-draggable" and len(sys.argv) > 2:
        st = load_state()
        st["draggable"] = sys.argv[2].lower() in ("1", "true", "yes", "on")
        save_state(st)
        apply_eww(st, reopen=False)
    elif cmd == "reset":
        st = load_state()
        st["x"], st["y"] = 24, 14
        save_state(st)
        apply_eww(st, reopen=True)
    elif cmd == "move":
        run_drag_overlay()
