#!/usr/bin/env python3
import configparser
import glob
import json
import os
import re
import subprocess
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk


def _esc(s):
    return GLib.markup_escape_text(str(s))


def _safe_group(title="", **kw):
    return Adw.PreferencesGroup(title=_esc(title), **kw)


def _safe_row(title="", subtitle="", **kw):
    return Adw.ActionRow(title=_esc(title), subtitle=_esc(subtitle), **kw)


HOME = os.path.expanduser("~")
WAYFIRE_INI = os.path.join(HOME, ".config/wayfire.ini")
WAYBAR_CFG = os.path.join(HOME, ".config/waybar/config.jsonc")
WAYBAR_CSS = os.path.join(HOME, ".config/waybar/style.css")
EWW_SCSS = os.path.join(HOME, ".config/eww/eww.scss")
EWW_RESTART = os.path.join(HOME, ".config/eww/scripts/eww-restart.sh")
DESKTOP_LAYER = os.path.join(HOME, ".config/wayfire/scripts/desktop-layer.py")
FOOT_INI = os.path.join(HOME, ".config/foot/foot.ini")
GTK3_INI = os.path.join(HOME, ".config/gtk-3.0/settings.ini")
GTK4_INI = os.path.join(HOME, ".config/gtk-4.0/settings.ini")
GTK4_CSS = os.path.join(HOME, ".config/gtk-4.0/gtk.css")
UTILS_SH = os.path.join(HOME, ".config/wayfire/scripts/workspace-utils.sh")
CC_PY = os.path.join(HOME, ".config/eww/scripts/control-center.py")
WIFI_PY = os.path.join(HOME, ".config/eww/scripts/wifi-ctl.py")
WALL_SH = os.path.join(HOME, ".config/wayfire/scripts/wallpaper.sh")
WALL_DIR = os.environ.get("WALLPAPER_DIR", os.path.join(HOME, "Pictures/Wallpapers"))
PROXY_STATE = os.path.join(HOME, ".cache/wayfire-proxy/state")

APP_CSS = """
window.background {
    background-color: rgba(20, 18, 24, 0.86);
    color: #e6e0e9;
}
.settings-sidebar {
    background-color: rgba(29, 27, 32, 0.72);
    border-right: 1px solid rgba(208, 188, 255, 0.14);
    padding: 12px 10px;
}
.settings-sidebar list {
    background: transparent;
}
.settings-sidebar row {
    border-radius: 999px;
    padding: 10px 14px;
    margin: 2px 0;
    color: #cac4d0;
    font-weight: 500;
}
.settings-sidebar row:hover {
    background-color: rgba(208, 188, 255, 0.12);
    color: #e6e0e9;
}
.settings-sidebar row:selected {
    background-color: #4f378b;
    color: #eaddff;
    font-weight: 700;
}
.sidebar-title {
    font-size: 18px;
    font-weight: 700;
    color: #eaddff;
    padding: 6px 12px 14px 12px;
}
.pill-btn {
    border-radius: 999px;
    padding: 6px 16px;
    font-weight: 600;
}
.accent-btn {
    background-color: #4f378b;
    color: #eaddff;
    border-radius: 999px;
    padding: 6px 16px;
    font-weight: 600;
}
.accent-btn:hover {
    background-color: #6750a4;
}
"""


def run_cmd(cmd, timeout=3):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(cmd, 1, "", "")


def run_bg(cmd):
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def detect_decor_section():
    if os.path.exists(WAYFIRE_INI):
        txt = open(WAYFIRE_INI, "r", encoding="utf-8", errors="ignore").read()
        if "[vectorator]" in txt:
            return "vectorator"
        if "[vecdecor]" in txt:
            return "vecdecor"
    return "vectorator"


def read_ini_value(path, section, key, default=""):
    if not os.path.exists(path):
        return default
    in_sec = False
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                in_sec = (s[1:-1].strip() == section)
                continue
            if in_sec and "=" in s and not s.startswith("#"):
                k, v = s.split("=", 1)
                if k.strip() == key:
                    return v.strip()
    return default


def write_ini_value(path, section, key, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()

    out = []
    in_sec = False
    sec_found = False
    key_written = False

    for line in lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if in_sec and not key_written:
                out.append(f"{key} = {value}\n")
                key_written = True
            in_sec = (s[1:-1].strip() == section)
            if in_sec:
                sec_found = True
            out.append(line)
            continue

        if in_sec and "=" in s and not s.startswith("#"):
            k = s.split("=", 1)[0].strip()
            if k == key:
                out.append(f"{key} = {value}\n")
                key_written = True
                continue
        out.append(line)

    if in_sec and not key_written:
        out.append(f"{key} = {value}\n")
    elif not sec_found:
        if out and not out[-1].endswith("\n"):
            out.append("\n")
        out.append(f"\n[{section}]\n{key} = {value}\n")

    with open(path, "w", encoding="utf-8") as f:
        f.writelines(out)


def list_icon_themes():
    found = set()
    for base in ("/usr/share/icons", os.path.expanduser("~/.local/share/icons"), os.path.expanduser("~/.icons")):
        if not os.path.isdir(base):
            continue
        for name in os.listdir(base):
            p = os.path.join(base, name)
            if os.path.isdir(p) and os.path.isfile(os.path.join(p, "index.theme")) and name not in ("default", "hicolor", "locolor"):
                found.add(name)
    return sorted(found, key=str.lower) or ["Papirus-Dark", "Adwaita"]


def list_fonts():
    try:
        r = run_cmd(["fc-list", ":", "family"], timeout=1)
        fams = set()
        for line in r.stdout.splitlines():
            for part in line.split(","):
                p = part.strip()
                if p:
                    fams.add(p)
        preferred = [f for f in ("Roboto", "Inter", "Google Sans", "JetBrainsMono Nerd Font", "Noto Sans") if f in fams]
        rest = sorted(fams - set(preferred), key=str.lower)
        return (preferred + rest) or ["Roboto", "Inter", "Sans"]
    except Exception:
        return ["Roboto", "Inter", "Sans"]


def update_gtk_setting(key, value):
    for ini in (GTK3_INI, GTK4_INI):
        os.makedirs(os.path.dirname(ini), exist_ok=True)
        cp = configparser.ConfigParser()
        if os.path.exists(ini):
            cp.read(ini)
        if "Settings" not in cp:
            cp["Settings"] = {}
        cp["Settings"][key] = str(value)
        with open(ini, "w", encoding="utf-8") as f:
            cp.write(f)


def regex_replace_file(path, pattern, repl, flags=0):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        txt = f.read()
    new_txt = re.sub(pattern, repl, txt, flags=flags)
    if new_txt != txt:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_txt)


def reload_waybar():
    run_cmd(["pkill", "-x", "waybar"])
    run_bg(["waybar"])


def parse_wayfire_shortcuts():
    bindings = {}
    commands = {}
    if not os.path.exists(WAYFIRE_INI):
        return []
    in_cmd = False
    with open(WAYFIRE_INI, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                in_cmd = (s == "[command]")
                continue
            if not in_cmd or "=" not in s or s.startswith("#"):
                continue
            k, v = [x.strip() for x in s.split("=", 1)]
            if k.startswith("binding_"):
                bindings[k[len("binding_"):]] = ("binding_" + k[len("binding_"):], v)
            elif k.startswith("repeatable_binding_"):
                bindings[k[len("repeatable_binding_"):]] = ("repeatable_binding_" + k[len("repeatable_binding_"):], v)
            elif k.startswith("command_"):
                commands[k[len("command_"):]] = v
    return [(name, bkey, bind, commands.get(name, "")) for name, (bkey, bind) in bindings.items()]


class WayfireSettingsWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Arcfire Settings")
        self.set_default_size(940, 640)

        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.toast_overlay.set_child(root)

        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sidebar.add_css_class("settings-sidebar")
        sidebar.set_size_request(220, -1)
        root.append(sidebar)

        title_lbl = Gtk.Label(label="󰒓  Settings", xalign=0)
        title_lbl.add_css_class("sidebar-title")
        sidebar.append(title_lbl)

        self.nav_list = Gtk.ListBox()
        self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        sidebar.append(self.nav_list)

        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        right_box.set_hexpand(True)
        root.append(right_box)

        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(True)
        self.header_title = Gtk.Label(label="Appearance")
        self.header_title.add_css_class("title")
        header.set_title_widget(self.header_title)
        right_box.append(header)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(150)
        self.stack.set_vexpand(True)
        right_box.append(self.stack)

        pages = [
            ("appearance", "󰏘  Appearance", self.build_appearance_page()),
            ("bar",        "󰕮  Bar & Widgets", self.build_bar_page()),
            ("display",    "󰍹  Display & Outputs", self.build_display_page()),
            ("network",    "󰖩  Network & Wi-Fi", self.build_network_page()),
            ("proxy",      "󰒄  System Proxy", self.build_proxy_page()),
            ("bluetooth",  "󰂯  Bluetooth", self.build_bluetooth_page()),
            ("wallpaper",  "󰸉  Wallpapers", self.build_wallpaper_page()),
            ("audio",      "󰕾  Audio & Notifs", self.build_audio_page()),
            ("shortcuts",  "󰌌  Shortcuts & Apps", self.build_shortcuts_page()),
        ]

        self.page_titles = {}
        for pid, label, widget in pages:
            self.page_titles[pid] = label.split("  ", 1)[-1]
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_child(widget)
            self.stack.add_named(sc, pid)

            row = Gtk.ListBoxRow()
            row.page_id = pid
            row.set_child(Gtk.Label(label=label, xalign=0))
            self.nav_list.append(row)

        self.nav_list.connect("row-selected", self.on_nav_selected)
        self.nav_list.select_row(self.nav_list.get_row_at_index(0))

    def toast(self, msg):
        self.toast_overlay.add_toast(Adw.Toast.new(msg))

    def on_nav_selected(self, _box, row):
        if row:
            pid = row.page_id
            self.stack.set_visible_child_name(pid)
            self.header_title.set_label(self.page_titles.get(pid, "Settings"))
            if pid == "network":
                self.refresh_wifi(False)
            elif pid == "bluetooth":
                self.refresh_bt(False)
            elif pid == "wallpaper":
                self.refresh_wallpapers()
            elif pid == "display":
                self.refresh_display()

    # -------------------------------------------------------------------------
    # 1. APPEARANCE
    # -------------------------------------------------------------------------
    def build_appearance_page(self):
        page = Adw.PreferencesPage()
        decor_sec = detect_decor_section()

        g_theme = _safe_group(title="Icons & Typography")
        page.add(g_theme)

        row_icon = _safe_row(title="Icon Theme", subtitle="Applies to GTK apps, Dock & App Launcher")
        self.dd_icon = Gtk.DropDown.new_from_strings(["Loading..."])
        btn_icon = Gtk.Button(label="Apply")
        btn_icon.add_css_class("accent-btn")
        btn_icon.connect("clicked", lambda *_: self.apply_icon_theme())
        box_i = Gtk.Box(spacing=8)
        box_i.set_valign(Gtk.Align.CENTER)
        box_i.append(self.dd_icon)
        box_i.append(btn_icon)
        row_icon.add_suffix(box_i)
        g_theme.add(row_icon)

        row_font = _safe_row(title="Interface Font & Size", subtitle="Updates GTK, Waybar & Eww")
        self.dd_font = Gtk.DropDown.new_from_strings(["Loading..."])
        spin_fsize = Gtk.SpinButton.new_with_range(9, 20, 1)
        spin_fsize.set_value(13)
        btn_font = Gtk.Button(label="Apply")
        btn_font.add_css_class("accent-btn")
        btn_font.connect("clicked", lambda *_: self.apply_font(int(spin_fsize.get_value())))
        box_f = Gtk.Box(spacing=8)
        box_f.set_valign(Gtk.Align.CENTER)
        box_f.append(self.dd_font)
        box_f.append(spin_fsize)
        box_f.append(btn_font)
        row_font.add_suffix(box_f)
        g_theme.add(row_font)

        def async_load_dropdowns():
            icons = list_icon_themes()
            fonts = list_fonts()
            cur_icon = run_cmd(["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"]).stdout.strip().strip("'")
            def update_ui():
                model_i = Gtk.StringList.new(icons)
                self.dd_icon.set_model(model_i)
                if cur_icon in icons:
                    self.dd_icon.set_selected(icons.index(cur_icon))
                model_f = Gtk.StringList.new(fonts)
                self.dd_font.set_model(model_f)
                if "Roboto" in fonts:
                    self.dd_font.set_selected(fonts.index("Roboto"))
            GLib.idle_add(update_ui)
        threading.Thread(target=async_load_dropdowns, daemon=True).start()

        g_fx = _safe_group(title="Window Corners, Blur & Opacity")
        page.add(g_fx)

        cur_rad = float(read_ini_value(WAYFIRE_INI, decor_sec, "rounded_corner_radius", "16") or 16)
        row_rad = _safe_row(title=f"Window Corner Radius ({decor_sec})", subtitle="Live-updates wayfire.ini")
        spin_rad = Gtk.SpinButton.new_with_range(0, 32, 1)
        spin_rad.set_value(cur_rad)
        spin_rad.set_valign(Gtk.Align.CENTER)
        spin_rad.connect("value-changed", lambda s: (write_ini_value(WAYFIRE_INI, decor_sec, "rounded_corner_radius", int(s.get_value())), self.toast(f"Corner radius: {int(s.get_value())}px")))
        row_rad.add_suffix(spin_rad)
        g_fx.add(row_rad)

        cur_boff = float(read_ini_value(WAYFIRE_INI, "blur", "kawase_offset", "5.0") or 5.0)
        row_blur = _safe_row(title="Kawase Blur Strength", subtitle="Adjusts Wayfire blur offset (1–12)")
        sc_blur = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 12, 0.5)
        sc_blur.set_size_request(180, -1)
        sc_blur.set_value(cur_boff)
        sc_blur.set_draw_value(True)
        sc_blur.connect("value-changed", lambda s: write_ini_value(WAYFIRE_INI, "blur", "kawase_offset", f"{s.get_value():.1f}"))
        row_blur.add_suffix(sc_blur)
        g_fx.add(row_blur)

        row_op = _safe_row(title="Global Glass Opacity", subtitle="Adjusts Waybar, Eww cards, Foot & GTK4 translucency")
        sc_op = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.40, 1.00, 0.02)
        sc_op.set_size_request(180, -1)
        sc_op.set_value(0.68)
        sc_op.set_draw_value(True)
        btn_op = Gtk.Button(label="Apply")
        btn_op.add_css_class("accent-btn")
        btn_op.connect("clicked", lambda *_: self.apply_global_opacity(round(sc_op.get_value(), 2)))
        box_op = Gtk.Box(spacing=8)
        box_op.set_valign(Gtk.Align.CENTER)
        box_op.append(sc_op)
        box_op.append(btn_op)
        row_op.add_suffix(box_op)
        g_fx.add(row_op)

        return page

    def apply_icon_theme(self):
        item = self.dd_icon.get_selected_item()
        if not item:
            return
        theme = item.get_string()
        update_gtk_setting("gtk-icon-theme-name", theme)
        run_cmd(["gsettings", "set", "org.gnome.desktop.interface", "icon-theme", theme])
        run_bg([os.path.join(HOME, ".config/eww/scripts/app-launcher.py"), "refresh"])
        run_cmd(["pkill", "-f", "wayfire-apps.py"])
        run_bg([os.path.join(HOME, ".config/eww/scripts/wayfire-apps.py"), "daemon"])
        self.toast(f"Icon theme set to {theme}")

    def apply_font(self, size):
        item = self.dd_font.get_selected_item()
        if not item:
            return
        font = item.get_string()
        update_gtk_setting("gtk-font-name", f"{font} {size}")
        run_cmd(["gsettings", "set", "org.gnome.desktop.interface", "font-name", f"{font} {size}"])
        regex_replace_file(WAYBAR_CSS, r'(\*\s*\{[^}]*font-family:)[^;]+(;)', rf'\1 "{font}", "JetBrainsMono Nerd Font", sans-serif\2', flags=re.S)
        regex_replace_file(WAYBAR_CSS, r'(\*\s*\{[^}]*font-size:\s*)\d+px(;)', rf'\g<1>{size}px\2', flags=re.S)
        regex_replace_file(EWW_SCSS, r'font-family:[^;]+;', f'font-family: "{font}", "JetBrainsMono Nerd Font", sans-serif;')
        reload_waybar()
        run_bg([EWW_RESTART])
        self.toast(f"Font applied: {font} {size}px")

    def apply_global_opacity(self, alpha):
        regex_replace_file(WAYBAR_CSS, r'(window#waybar\s*\{[^}]*background:\s*rgba\(\d+,\s*\d+,\s*\d+,\s*)[0-9.]+(\);)', rf'\g<1>{alpha}\2', flags=re.S)
        regex_replace_file(EWW_SCSS, r'(\.(?:card|dock-pill|cc-sidebar|launcher-popup|power-popup|cal-popup|ctx-popup|wifi-popup)[^{]*\{[^}]*background-color:\s*rgba\(\d+,\s*\d+,\s*\d+,\s*)[0-9.]+(\);)', rf'\g<1>{alpha}\2', flags=re.S)
        write_ini_value(FOOT_INI, "colors-dark", "alpha", f"{alpha:.2f}")
        regex_replace_file(GTK4_CSS, r'(--window-bg-color:\s*rgba\(\d+,\s*\d+,\s*\d+,\s*)[0-9.]+(\);)', rf'\g<1>{alpha}\2')
        reload_waybar()
        run_bg([EWW_RESTART])
        self.toast(f"Global glass opacity set to {int(alpha * 100)}%")

    # -------------------------------------------------------------------------
    # 2. BAR & WIDGETS
    # -------------------------------------------------------------------------
    def build_bar_page(self):
        page = Adw.PreferencesPage()

        g_bar = _safe_group(title="Top Bar (Waybar)")
        page.add(g_bar)

        row_h = _safe_row(title="Bar Height (px)", subtitle="Reloads Waybar automatically")
        spin_h = Gtk.SpinButton.new_with_range(26, 56, 2)
        spin_h.set_value(36)
        btn_h = Gtk.Button(label="Apply")
        btn_h.add_css_class("accent-btn")
        btn_h.connect("clicked", lambda *_: (regex_replace_file(WAYBAR_CFG, r'"height":\s*\d+', f'"height": {int(spin_h.get_value())}'), reload_waybar(), self.toast("Waybar height updated")))
        bh = Gtk.Box(spacing=8)
        bh.set_valign(Gtk.Align.CENTER)
        bh.append(spin_h)
        bh.append(btn_h)
        row_h.add_suffix(bh)
        g_bar.add(row_h)

        row_style = _safe_row(title="Bar Shape", subtitle="Switch between Top-Connected or Floating Pill")
        btn_flush = Gtk.Button(label="Flush Top")
        btn_flush.add_css_class("pill-btn")
        btn_flush.connect("clicked", lambda *_: self.set_bar_shape("flush"))
        btn_float = Gtk.Button(label="Floating Pill")
        btn_float.add_css_class("pill-btn")
        btn_float.connect("clicked", lambda *_: self.set_bar_shape("float"))
        bs = Gtk.Box(spacing=8)
        bs.set_valign(Gtk.Align.CENTER)
        bs.append(btn_flush)
        bs.append(btn_float)
        row_style.add_suffix(bs)
        g_bar.add(row_style)

        g_wid = _safe_group(title="Desktop Widgets & Dock")
        page.add(g_wid)

        drag_st_r = run_cmd([DESKTOP_LAYER, "status"]).stdout.strip()
        drag_st = json.loads(drag_st_r) if drag_st_r.startswith("{") else {"draggable": False}

        row_drag = _safe_row(
            title="Draggable Desktop Widgets",
            subtitle="Grab & drag Clock, Weather, and Quick Chips directly on the desktop",
        )
        sw_drag = Gtk.Switch(active=bool(drag_st.get("draggable", False)))
        sw_drag.set_valign(Gtk.Align.CENTER)
        sw_drag.connect(
            "state-set",
            lambda _s, on: (
                run_bg([DESKTOP_LAYER, "set-draggable", "true" if on else "false"]),
                self.toast("Widgets unlocked — drag any card on desktop!" if on else "Desktop widgets locked"),
                False,
            )[2],
        )
        btn_reset = Gtk.Button(label="Reset Pos")
        btn_reset.add_css_class("pill-btn")
        btn_reset.set_valign(Gtk.Align.CENTER)
        btn_reset.connect("clicked", lambda *_: (run_bg([DESKTOP_LAYER, "reset"]), self.toast("Widget positions reset")))
        bd = Gtk.Box(spacing=10)
        bd.set_valign(Gtk.Align.CENTER)
        bd.append(btn_reset)
        bd.append(sw_drag)
        row_drag.add_suffix(bd)
        g_wid.add(row_drag)

        for title, sub, cmd in [
            ("Toggle Bottom Dock", "Open or close the bottom full-color app dock", ["eww", "open", "--toggle", "md3_dock"]),
            ("Reload Waybar", "Restart top bar cleanly", None),
            ("Reload Desktop, Dock & Notifications", "Restart Eww, Desktop Layer & Mako cleanly", None),
        ]:
            r = _safe_row(title=title, subtitle=sub)
            b = Gtk.Button(label="Run")
            b.add_css_class("accent-btn")
            b.set_valign(Gtk.Align.CENTER)
            if title == "Reload Waybar":
                b.connect("clicked", lambda *_: (reload_waybar(), self.toast("Waybar reloaded")))
            elif title.startswith("Reload Desktop"):
                b.connect("clicked", lambda *_: (run_bg([EWW_RESTART]), run_bg(["makoctl", "reload"]), self.toast("Desktop, Dock & Mako reloaded")))
            else:
                b.connect("clicked", lambda _b, c=cmd: run_bg(c))
            r.add_suffix(b)
            g_wid.add(r)

        return page

    def set_bar_shape(self, mode):
        if mode == "flush":
            regex_replace_file(WAYBAR_CFG, r'"margin-top":\s*\d+', '"margin-top": 0')
            regex_replace_file(WAYBAR_CFG, r'"margin-left":\s*\d+', '"margin-left": 0')
            regex_replace_file(WAYBAR_CFG, r'"margin-right":\s*\d+', '"margin-right": 0')
            regex_replace_file(WAYBAR_CSS, r'(window#waybar\s*\{[^}]*border-radius:)[^;]+(;)', r'\1 0 0 18px 18px\2', flags=re.S)
        else:
            regex_replace_file(WAYBAR_CFG, r'"margin-top":\s*\d+', '"margin-top": 6')
            regex_replace_file(WAYBAR_CFG, r'"margin-left":\s*\d+', '"margin-left": 10')
            regex_replace_file(WAYBAR_CFG, r'"margin-right":\s*\d+', '"margin-right": 10')
            regex_replace_file(WAYBAR_CSS, r'(window#waybar\s*\{[^}]*border-radius:)[^;]+(;)', r'\1 18px\2', flags=re.S)
        reload_waybar()
        self.toast(f"Bar style: {mode}")

    # -------------------------------------------------------------------------
    # 3. DISPLAY & OUTPUTS (Resolution, Refresh Rate & Scaling)
    # -------------------------------------------------------------------------
    def build_display_page(self):
        page = Adw.PreferencesPage()
        self.g_displays = _safe_group(title="Connected Monitors & Outputs")
        page.add(self.g_displays)

        row_ref = _safe_row(title="Refresh Displays", subtitle="Scan connected monitors & modes")
        btn_ref = Gtk.Button(label="Scan")
        btn_ref.add_css_class("accent-btn")
        btn_ref.set_valign(Gtk.Align.CENTER)
        btn_ref.connect("clicked", lambda *_: self.refresh_display())
        row_ref.add_suffix(btn_ref)

        g_ctrl = _safe_group(title="Display Controls")
        g_ctrl.add(row_ref)
        page.add(g_ctrl)

        self.display_rows = []
        return page

    def refresh_display(self):
        def worker():
            raw = run_cmd(["wlr-randr"]).stdout
            GLib.idle_add(self._parse_and_populate_wlr_randr, raw)
        threading.Thread(target=worker, daemon=True).start()

    def _parse_and_populate_wlr_randr(self, raw_text):
        for r in self.display_rows:
            self.g_displays.remove(r)
        self.display_rows.clear()

        if not raw_text.strip():
            r = _safe_row(title="No outputs detected", subtitle="Make sure wlr-randr is installed")
            self.g_displays.add(r)
            self.display_rows.append(r)
            return

        blocks = []
        current_block_lines = []
        for line in raw_text.splitlines():
            if line and not line.startswith(" "):
                if current_block_lines:
                    blocks.append(current_block_lines)
                current_block_lines = [line]
            else:
                if current_block_lines:
                    current_block_lines.append(line)
        if current_block_lines:
            blocks.append(current_block_lines)

        for block in blocks:
            header = block[0]
            parts = header.split()
            out_name = parts[0]
            desc = " ".join(parts[1:]).strip("()")

            modes = []
            scale = "1"

            for line in block[1:]:
                l = line.strip()
                if l.startswith("Scale:"):
                    scale = l.split(":", 1)[1].strip()
                elif "px," in l or "current" in l:
                    modes.append(l)

            g_out = _safe_group(title=f"󰍹  Output: {out_name}", description=desc)
            self.g_displays.add(g_out)
            self.display_rows.append(g_out)

            mode_strings = []
            for m in modes:
                clean_m = m.split("px,")[0].strip() + "px @" + m.split("px,")[1].split("Hz")[0].strip() + "Hz"
                if clean_m not in mode_strings:
                    mode_strings.append(clean_m)

            if not mode_strings:
                mode_strings = ["Auto"]

            row_mode = _safe_row(title="Resolution & Refresh Rate", subtitle="Select display mode")
            dd_mode = Gtk.DropDown.new_from_strings(mode_strings)
            dd_mode.set_valign(Gtk.Align.CENTER)

            for idx, ms in enumerate(mode_strings):
                if "current" in modes[idx]:
                    dd_mode.set_selected(idx)
                    break

            btn_apply = Gtk.Button(label="Apply Mode")
            btn_apply.add_css_class("accent-btn")
            btn_apply.set_valign(Gtk.Align.CENTER)

            def make_apply_cb(o_name, d_drop, m_strs):
                def cb(*_):
                    idx = d_drop.get_selected()
                    if idx < len(m_strs):
                        sel = m_strs[idx]
                        res_part = sel.split("px")[0].strip()
                        hz_part = sel.split("@")[1].replace("Hz", "").strip()
                        cmd = ["wlr-randr", "--output", o_name, "--mode", f"{res_part}@{hz_part}Hz"]
                        run_bg(cmd)
                        self.toast(f"Applied {res_part} @ {hz_part}Hz to {o_name}")
                        GLib.timeout_add(1000, lambda: (self.refresh_display(), False)[1])
                return cb

            btn_apply.connect("clicked", make_apply_cb(out_name, dd_mode, mode_strings))

            box_m = Gtk.Box(spacing=8)
            box_m.set_valign(Gtk.Align.CENTER)
            box_m.append(dd_mode)
            box_m.append(btn_apply)
            row_mode.add_suffix(box_m)
            g_out.add(row_mode)
            self.display_rows.append(row_mode)

            row_scale = _safe_row(title="UI Scale Factor", subtitle=f"Current scale: {scale}")
            spin_scale = Gtk.SpinButton.new_with_range(0.5, 3.0, 0.25)
            spin_scale.set_digits(2)
            try:
                spin_scale.set_value(float(scale))
            except ValueError:
                spin_scale.set_value(1.0)
            spin_scale.set_valign(Gtk.Align.CENTER)

            btn_scale = Gtk.Button(label="Set Scale")
            btn_scale.add_css_class("pill-btn")
            btn_scale.set_valign(Gtk.Align.CENTER)

            def make_scale_cb(o_name, s_spin):
                def cb(*_):
                    val = s_spin.get_value()
                    run_bg(["wlr-randr", "--output", o_name, "--scale", str(val)])
                    self.toast(f"Scaling {o_name} to {val}x")
                return cb

            btn_scale.connect("clicked", make_scale_cb(out_name, spin_scale))

            box_s = Gtk.Box(spacing=8)
            box_s.set_valign(Gtk.Align.CENTER)
            box_s.append(spin_scale)
            box_s.append(btn_scale)
            row_scale.add_suffix(box_s)
            g_out.add(row_scale)
            self.display_rows.append(row_scale)

    # -------------------------------------------------------------------------
    # 4. NETWORK & WI-FI
    # -------------------------------------------------------------------------
    def build_network_page(self):
        page = Adw.PreferencesPage()
        g_top = _safe_group(title="Wi-Fi Status")
        page.add(g_top)

        self.row_wifi_st = _safe_row(title="Wi-Fi Radio", subtitle="Checking...")
        self.sw_wifi = Gtk.Switch()
        self.sw_wifi.set_valign(Gtk.Align.CENTER)
        self.sw_wifi.connect("state-set", self.on_wifi_switch)
        btn_scan = Gtk.Button(label="Scan")
        btn_scan.add_css_class("accent-btn")
        btn_scan.set_valign(Gtk.Align.CENTER)
        btn_scan.connect("clicked", lambda *_: self.refresh_wifi(True))
        bx = Gtk.Box(spacing=10)
        bx.set_valign(Gtk.Align.CENTER)
        bx.append(btn_scan)
        bx.append(self.sw_wifi)
        self.row_wifi_st.add_suffix(bx)
        g_top.add(self.row_wifi_st)

        self.g_wifi_nets = _safe_group(title="Available Networks")
        page.add(self.g_wifi_nets)
        self.wifi_rows = []
        return page

    def on_wifi_switch(self, _sw, state):
        run_bg(["nmcli", "radio", "wifi", "on" if state else "off"])
        GLib.timeout_add(900, lambda: (self.refresh_wifi(False), False)[1])
        return False

    def refresh_wifi(self, rescan):
        def worker():
            info_r = run_cmd([WIFI_PY, "info"], timeout=5).stdout.strip()
            info = json.loads(info_r) if info_r.startswith("{") else {"enabled": False, "active": "Offline", "ip": "--"}
            if rescan:
                run_cmd(["nmcli", "dev", "wifi", "rescan"], timeout=8)
            nets_r = run_cmd([WIFI_PY, "list"], timeout=6).stdout.strip()
            nets = json.loads(nets_r) if nets_r.startswith("[") else []
            GLib.idle_add(self._populate_wifi, info, nets)
        threading.Thread(target=worker, daemon=True).start()

    def _populate_wifi(self, info, nets):
        self.row_wifi_st.set_subtitle(_esc(f"{info['active']}  ·  IP: {info['ip']}"))
        self.sw_wifi.handler_block_by_func(self.on_wifi_switch)
        self.sw_wifi.set_active(bool(info["enabled"]))
        self.sw_wifi.handler_unblock_by_func(self.on_wifi_switch)

        for r in self.wifi_rows:
            self.g_wifi_nets.remove(r)
        self.wifi_rows.clear()

        for n in nets:
            r = _safe_row(
                title=f"{n['icon']}  {n['ssid']}",
                subtitle=f"Signal: {n['signal']}%{'  ·  Connected' if n['active'] else ''}",
            )
            btn = Gtk.Button(label="Disconnect" if n["active"] else "Connect")
            btn.add_css_class("pill-btn" if n["active"] else "accent-btn")
            btn.set_valign(Gtk.Align.CENTER)
            if n["active"]:
                btn.connect("clicked", lambda *_: (run_bg([WIFI_PY, "disconnect"]), GLib.timeout_add(1000, lambda: (self.refresh_wifi(False), False)[1])))
            else:
                btn.connect("clicked", lambda _b, ssid=n["ssid"], sec=n["secured"]: self.connect_wifi_dialog(ssid, sec))
            r.add_suffix(btn)
            self.g_wifi_nets.add(r)
            self.wifi_rows.append(r)

    def connect_wifi_dialog(self, ssid, secured):
        if run_cmd(["nmcli", "connection", "show", ssid]).returncode == 0 or not secured:
            threading.Thread(target=lambda: (run_cmd(["nmcli", "dev", "wifi", "connect", ssid], timeout=12), GLib.idle_add(self.refresh_wifi, False)), daemon=True).start()
            self.toast(f"Connecting to {ssid}...")
            return
        dlg = Gtk.Window(transient_for=self, modal=True, title=f"Connect to {ssid}")
        dlg.set_default_size(340, 140)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18, margin_bottom=18, margin_start=18, margin_end=18)
        ent = Gtk.PasswordEntry()
        ent.set_placeholder_text("Wi-Fi Password")
        box.append(ent)
        btn = Gtk.Button(label="Connect")
        btn.add_css_class("accent-btn")

        def do_conn(*_):
            pw = ent.get_text()
            dlg.close()
            self.toast(f"Connecting to {ssid}...")
            threading.Thread(target=lambda: (run_cmd([WIFI_PY, "connect", ssid, pw], timeout=15), GLib.idle_add(self.refresh_wifi, False)), daemon=True).start()

        btn.connect("clicked", do_conn)
        ent.connect("activate", do_conn)
        box.append(btn)
        dlg.set_child(box)
        dlg.present()

    # -------------------------------------------------------------------------
    # 5. SYSTEM PROXY
    # -------------------------------------------------------------------------
    def build_proxy_page(self):
        page = Adw.PreferencesPage()
        g = _safe_group(title="System Proxy (Shell + GTK + Browsers)")
        page.add(g)

        cur_st = open(PROXY_STATE).read().strip() if os.path.exists(PROXY_STATE) else "OFF"
        self.row_proxy_st = _safe_row(title="Current Proxy Status", subtitle=cur_st)
        g.add(self.row_proxy_st)

        row_proto = _safe_row(title="Protocol")
        dd_proto = Gtk.DropDown.new_from_strings(["http", "socks5"])
        dd_proto.set_valign(Gtk.Align.CENTER)
        row_proto.add_suffix(dd_proto)
        g.add(row_proto)

        row_host = _safe_row(title="Proxy Host")
        ent_host = Gtk.Entry(text="127.0.0.1")
        ent_host.set_valign(Gtk.Align.CENTER)
        row_host.add_suffix(ent_host)
        g.add(row_host)

        row_port = _safe_row(title="Proxy Port")
        ent_port = Gtk.Entry(text="10808")
        ent_port.set_valign(Gtk.Align.CENTER)
        row_port.add_suffix(ent_port)
        g.add(row_port)

        row_act = _safe_row(title="Apply Changes", subtitle="Updates Fish, Bash, GTK & Chromium/Helium proxy")
        btn_on = Gtk.Button(label="Enable Proxy")
        btn_on.add_css_class("accent-btn")
        btn_off = Gtk.Button(label="Disable")
        btn_off.add_css_class("pill-btn")

        def do_apply(*_):
            proto = "socks5" if dd_proto.get_selected() == 1 else "http"
            run_cmd([CC_PY, "proxy-apply", proto, ent_host.get_text(), ent_port.get_text()], timeout=5)
            st = open(PROXY_STATE).read().strip() if os.path.exists(PROXY_STATE) else "ON"
            self.row_proxy_st.set_subtitle(_esc(st))
            self.toast(f"Proxy enabled ({proto})")

        def do_off(*_):
            run_cmd([CC_PY, "proxy-off"], timeout=5)
            self.row_proxy_st.set_subtitle("OFF")
            self.toast("Proxy disabled")

        btn_on.connect("clicked", do_apply)
        btn_off.connect("clicked", do_off)
        bx = Gtk.Box(spacing=8)
        bx.set_valign(Gtk.Align.CENTER)
        bx.append(btn_off)
        bx.append(btn_on)
        row_act.add_suffix(bx)
        g.add(row_act)
        return page

    # -------------------------------------------------------------------------
    # 6. BLUETOOTH
    # -------------------------------------------------------------------------
    def build_bluetooth_page(self):
        page = Adw.PreferencesPage()
        g_top = _safe_group(title="Bluetooth Adapter")
        page.add(g_top)

        row_bt = _safe_row(title="Bluetooth Power", subtitle="Toggle radio & scan for nearby devices")
        self.sw_bt = Gtk.Switch()
        self.sw_bt.set_valign(Gtk.Align.CENTER)
        self.sw_bt.connect("state-set", self.on_bt_switch)
        btn_scan = Gtk.Button(label="Scan (5s)")
        btn_scan.add_css_class("accent-btn")
        btn_scan.connect("clicked", lambda *_: (self.toast("Scanning Bluetooth..."), self.refresh_bt(True)))
        bx = Gtk.Box(spacing=10)
        bx.set_valign(Gtk.Align.CENTER)
        bx.append(btn_scan)
        bx.append(self.sw_bt)
        row_bt.add_suffix(bx)
        g_top.add(row_bt)

        self.g_bt_devs = _safe_group(title="Devices")
        page.add(self.g_bt_devs)
        self.bt_rows = []
        return page

    def on_bt_switch(self, _sw, state):
        run_bg(["bluetoothctl", "power", "on" if state else "off"])
        GLib.timeout_add(800, lambda: (self.refresh_bt(False), False)[1])
        return False

    def refresh_bt(self, scan):
        def worker():
            powered = "Powered: yes" in run_cmd(["bluetoothctl", "show"]).stdout
            if scan and powered:
                run_cmd(["bluetoothctl", "--timeout", "5", "scan", "on"], timeout=7)
            devs = []
            seen = set()
            for line in run_cmd(["bluetoothctl", "devices"]).stdout.splitlines():
                if not line.startswith("Device "):
                    continue
                parts = line.split(" ", 2)
                if len(parts) < 3 or parts[1] in seen:
                    continue
                seen.add(parts[1])
                info = run_cmd(["bluetoothctl", "info", parts[1]]).stdout
                devs.append({"mac": parts[1], "name": parts[2].strip(), "connected": "Connected: yes" in info, "paired": "Paired: yes" in info})
            GLib.idle_add(self._populate_bt, powered, devs)
        threading.Thread(target=worker, daemon=True).start()

    def _populate_bt(self, powered, devs):
        self.sw_bt.handler_block_by_func(self.on_bt_switch)
        self.sw_bt.set_active(powered)
        self.sw_bt.handler_unblock_by_func(self.on_bt_switch)
        for r in self.bt_rows:
            self.g_bt_devs.remove(r)
        self.bt_rows.clear()
        for d in devs:
            r = _safe_row(title=f"󰂯  {d['name']}", subtitle=f"{d['mac']}  ·  {'Connected' if d['connected'] else ('Paired' if d['paired'] else 'Available')}")
            b = Gtk.Button(label="Disconnect" if d["connected"] else "Connect")
            b.add_css_class("pill-btn" if d["connected"] else "accent-btn")
            b.set_valign(Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, mac=d["mac"]: (run_bg([CC_PY, "bt-toggle-dev", mac]), GLib.timeout_add(1400, lambda: (self.refresh_bt(False), False)[1])))
            r.add_suffix(b)
            self.g_bt_devs.add(r)
            self.bt_rows.append(r)

    # -------------------------------------------------------------------------
    # 7. WALLPAPERS
    # -------------------------------------------------------------------------
    def build_wallpaper_page(self):
        page = Adw.PreferencesPage()
        g_ctrl = _safe_group(title="Dynamic Wallpaper Engine (awww)")
        page.add(g_ctrl)

        row_c = _safe_row(title="Quick Controls", subtitle=f"Folder: {WALL_DIR}")
        bx = Gtk.Box(spacing=6)
        bx.set_valign(Gtk.Align.CENTER)
        for lbl, arg in [("Prev", "prev"), ("Random", "random"), ("Next", "next"), ("Toggle Auto", "toggle-auto")]:
            b = Gtk.Button(label=lbl)
            b.add_css_class("accent-btn" if arg == "next" else "pill-btn")
            b.connect("clicked", lambda _b, a=arg: (run_bg([WALL_SH, a]), GLib.timeout_add(400, lambda: (self.refresh_wallpapers(), False)[1])))
            bx.append(b)
        row_c.add_suffix(bx)
        g_ctrl.add(row_c)

        self.g_walls = _safe_group(title="Available Wallpapers")
        page.add(self.g_walls)
        self.wall_rows = []
        return page

    def refresh_wallpapers(self):
        for r in self.wall_rows:
            self.g_walls.remove(r)
        self.wall_rows.clear()
        cur_f = os.path.join(HOME, ".cache/wayfire-wallpaper/current")
        cur = open(cur_f).read().strip() if os.path.exists(cur_f) else ""
        files = []
        if os.path.isdir(WALL_DIR):
            for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp", "*.gif"):
                files.extend(glob.glob(os.path.join(WALL_DIR, "**", ext), recursive=True))
        for p in sorted(files, key=lambda x: os.path.basename(x).lower())[:50]:
            name = os.path.basename(p)
            r = _safe_row(title=name, subtitle="Active wallpaper" if p == cur else p)
            b = Gtk.Button(label="Active" if p == cur else "Apply")
            b.add_css_class("pill-btn" if p == cur else "accent-btn")
            b.set_valign(Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, wp=p: (run_bg([CC_PY, "wall-set", wp]), self.toast(f"Wallpaper: {os.path.basename(wp)}"), GLib.timeout_add(500, lambda: (self.refresh_wallpapers(), False)[1])))
            r.add_suffix(b)
            self.g_walls.add(r)
            self.wall_rows.append(r)

    # -------------------------------------------------------------------------
    # 8. AUDIO & DISPLAY
    # -------------------------------------------------------------------------
    def build_audio_page(self):
        page = Adw.PreferencesPage()
        st_r = run_cmd([CC_PY, "state"]).stdout.strip()
        st = json.loads(st_r) if st_r.startswith("{") else {"vol": 50, "bright": 70, "night": False, "dnd": False, "muted": False}

        g_aud = _safe_group(title="Audio (PipeWire)")
        page.add(g_aud)

        row_v = _safe_row(title="Output Volume")
        sc_v = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        sc_v.set_size_request(220, -1)
        sc_v.set_value(st.get("vol", 50))
        sc_v.set_draw_value(True)
        sc_v.connect("value-changed", lambda s: run_bg([CC_PY, "set-vol", str(int(s.get_value()))]))
        row_v.add_suffix(sc_v)
        g_aud.add(row_v)

        row_m = _safe_row(title="Audio Mixer", subtitle="Open full PipeWire/PulseAudio mixer")
        bm = Gtk.Button(label="Open pavucontrol")
        bm.add_css_class("accent-btn")
        bm.set_valign(Gtk.Align.CENTER)
        bm.connect("clicked", lambda *_: run_bg(["pavucontrol"]))
        row_m.add_suffix(bm)
        g_aud.add(row_m)

        g_disp = _safe_group(title="Display & Notifications")
        page.add(g_disp)

        row_b = _safe_row(title="Screen Brightness")
        sc_b = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 1)
        sc_b.set_size_request(220, -1)
        sc_b.set_value(st.get("bright", 70))
        sc_b.set_draw_value(True)
        sc_b.connect("value-changed", lambda s: run_bg([CC_PY, "set-bright", str(int(s.get_value()))]))
        row_b.add_suffix(sc_b)
        g_disp.add(row_b)

        row_nl = _safe_row(title="Night Light (4500K)", subtitle="Warm screen color via wlsunset")
        sw_nl = Gtk.Switch(active=bool(st.get("night")))
        sw_nl.set_valign(Gtk.Align.CENTER)
        sw_nl.connect("state-set", lambda *_: (run_bg([CC_PY, "toggle-night"]), False)[1])
        row_nl.add_suffix(sw_nl)
        g_disp.add(row_nl)

        row_dnd = _safe_row(title="Do Not Disturb", subtitle="Silence Mako popup notifications")
        sw_dnd = Gtk.Switch(active=bool(st.get("dnd")))
        sw_dnd.set_valign(Gtk.Align.CENTER)
        sw_dnd.connect("state-set", lambda *_: (run_bg([CC_PY, "toggle-dnd"]), False)[1])
        row_dnd.add_suffix(sw_dnd)
        g_disp.add(row_dnd)

        return page

    # -------------------------------------------------------------------------
    # 9. SHORTCUTS & DEFAULT APPS
    # -------------------------------------------------------------------------
    def build_shortcuts_page(self):
        page = Adw.PreferencesPage()

        g_apps = _safe_group(title="Default Workspace Apps")
        page.add(g_apps)
        for var, label, default in [
            ("TERMINAL", "Terminal", "foot"),
            ("BROWSER",  "Web Browser", "helium-browser"),
            ("FILES",    "File Manager", "nautilus"),
        ]:
            cur = default
            if os.path.exists(UTILS_SH):
                m = re.search(rf'{var}="\$\{{{var}:-([^}}]+)\}}"', open(UTILS_SH).read())
                if m:
                    cur = m.group(1)
            r = _safe_row(title=label, subtitle=f"Used by shortcuts, dock & launcher ({var})")
            ent = Gtk.Entry(text=cur)
            ent.set_valign(Gtk.Align.CENTER)
            btn = Gtk.Button(label="Save")
            btn.add_css_class("accent-btn")
            btn.connect(
                "clicked",
                lambda _b, v=var, e=ent: (
                    regex_replace_file(UTILS_SH, rf'{v}="\$\{{{v}:-[^}}]+\}}"', f'{v}="${{{v}:-{e.get_text().strip()}}}"'),
                    self.toast(f"Saved {v} = {e.get_text().strip()}"),
                ),
            )
            bx = Gtk.Box(spacing=8)
            bx.set_valign(Gtk.Align.CENTER)
            bx.append(ent)
            bx.append(btn)
            r.add_suffix(bx)
            g_apps.add(r)

        g_keys = _safe_group(title="Wayfire Keybindings (~/.config/wayfire.ini)")
        page.add(g_keys)
        for name, bkey, bind, cmd in parse_wayfire_shortcuts():
            r = _safe_row(title=name.replace("_", " ").title(), subtitle=cmd[:56])
            ent = Gtk.Entry(text=bind)
            ent.set_size_request(210, -1)
            ent.set_valign(Gtk.Align.CENTER)
            btn = Gtk.Button(label="Save")
            btn.add_css_class("pill-btn")
            btn.connect(
                "clicked",
                lambda _b, k=bkey, e=ent: (
                    write_ini_value(WAYFIRE_INI, "command", k, e.get_text().strip()),
                    self.toast(f"Updated {k}"),
                ),
            )
            bx = Gtk.Box(spacing=6)
            bx.set_valign(Gtk.Align.CENTER)
            bx.append(ent)
            bx.append(btn)
            r.add_suffix(bx)
            g_keys.add(r)

        return page


class WayfireSettingsApp(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id="org.wayfire.settings",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )

    def do_activate(self):
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        prov = Gtk.CssProvider()
        prov.load_from_data(APP_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        win = self.props.active_window
        if not win:
            win = WayfireSettingsWindow(self)
        win.present()


if __name__ == "__main__":
    WayfireSettingsApp().run(None)
