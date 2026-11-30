# Arcfire

![Wayfire](https://img.shields.io/badge/Compositor-Wayfire-D0BCFF?style=for-the-badge)
![Material Design 3](https://img.shields.io/badge/Theme-Material%20You%20Dark-4F378B?style=for-the-badge)
![GTK4](https://img.shields.io/badge/Widgets%20%26%20Settings-GTK4%20%2B%20Eww-EFB8C8?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-a6e3a1?style=for-the-badge)

**Arcfire** is a lightweight, frosted-glass **Material Design 3 (Material You Dark)** desktop environment built on **Wayfire**, combining smooth animations, Kawase blur, real drag-and-drop desktop widgets, a smart Intelli-Hide full-color dock, an Android-style Control Center, and a native GTK4/Libadwaita Settings app.

![[[1.png](https://github.com/Arconize/ArcFire/blob/main/screenshots/1.png)]]

---

## Features

- **Wayfire Compositor:** Modular plugin stack with Kawase frosted blur, smooth `sigmoid` window & popup animations, and `vecdecor` rounded corners.
- **Top Bar (Waybar):** Flush top-connected glass bar with rounded bottom corners, live **`US / IR`** keyboard indicator, Brightness (scroll), Volume, Wi-Fi, Wallpaper, Control Center, Power pill, and native right-click popup menus.
- **Smart Intelli-Hide Bottom Dock (Eww):** Full-color icons for pinned + running apps; stays visible on empty desktop and auto-hides whenever a window is maximized, fullscreen, or overlaps the dock.
- **Native Draggable Desktop Widgets (`gtk4-layer-shell` + Cairo):** Frosted scalloped Google Material You analog clock, live weather card, quick Settings/Proxy chips with **true drag-and-drop positioning**, plus a cursor-positioned **Desktop Right-Click Menu**.
- **All-in-One Android Control Center (Eww):** Multi-page right sidebar with inline Wi-Fi, Bluetooth, System Proxy (Bash/Fish/GTK/Chromium), Wallpaper switcher, Night Light, Do Not Disturb, and Brightness/Volume sliders.
- **Material 3 App Launcher & Utils (Eww):** Live search, full-color icons (including **Wine** apps), quick utility tiles, and dynamic dock-aligned popup.
- **Native Settings Window (`wayfire-settings.py`):** Full GTK4 + Libadwaita app (`Super + I`) to customize Bar, Icons, Fonts, Opacity, Corner Radius, Blur, Draggable Widgets, Wi-Fi, Proxy, Bluetooth, Wallpapers, and Keybindings.
- **Google Pixel Material You Lock Screen (`hyprlock`):** Blurred live desktop wallpaper, stacked two-line clock, At-a-Glance weather, battery/layout pill, and standby-safe `swayidle` locking.
- **Persian (Windows `KBDFA.DLL`) + English Layout:** Toggle seamlessly with `Super + Space`.
- **XDG Desktop Portals Ready:** Native file chooser (`Browse` / `Open File`) works out of the box across browsers, Electron apps, and Flatpaks.

---

## Quick Installation

~~~bash
git clone https://github.com/YOUR_USERNAME/Arcfire.git
cd Arcfire
./install.sh
~~~

### Installer Options
- `./install.sh --no-deps` — Deploy Arcfire configs & scripts only (skip installing system packages).
- `./install.sh --yes` — Non-interactive install.
- `./uninstall.sh` — Restore your most recent `~/.config-backup-arcfire-*` snapshot.

---

## Keybindings

| Shortcut | Action |
| :--- | :--- |
| `Super + D` / `Super + X` | Material 3 App Launcher & Utils |
| `Super + I` / `Super + ,` | Arcfire Settings Window (GTK4) |
| `Super + Shift + C` | Android Control Center Sidebar |
| `Super + Esc` | Power & Session Menu |
| `Super + Enter` | Terminal (`foot`) |
| `Super + B` / `Super + E` | Browser (`helium-browser`) / Files (`nautilus`) |
| `Super + Space` | Switch Keyboard (`US` <-> `Persian Windows`) |
| `Super + W` / `Super + Shift + W` | Next Wallpaper / Inline Wallpaper Picker |
| `Print` / `Super + Shift + S` | Screenshot Region (clipboard + `~/Pictures/Screenshots`) |
| `Super + Alt + L` | Material You Lock Screen (`hyprlock`) |
| `Super + Tab` / `Super + A` | Workspace Grid (`expo`) / Window Overview (`scale`) |
| `Super + 1-4` | Switch Workspace (`+ Shift` moves focused window) |
| `Super + Arrows` | Snap Window to Grid (`Super + M` maximize, `Super + F` fullscreen) |
| `Super + Q` | Close Focused Window |

---

## License

MIT
