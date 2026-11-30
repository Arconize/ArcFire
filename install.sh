#!/usr/bin/env bash
set -euo pipefail

if [ "${EUID:-$(id -u)}" -eq 0 ]; then
    printf '\033[1;31m[ERROR]\033[0m Do not run ./install.sh with sudo!\n'
    echo "Run it as your normal user:  ./install.sh"
    echo "(The script will prompt for sudo automatically only when installing system packages.)"
    exit 1
fi

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG_SRC="$REPO_DIR/config"
BACKUP_DIR="$HOME/.config-backup-arcfire-$(date +%Y%m%d-%H%M%S)"
INSTALL_DEPS=1
AUTO_YES=0
USE_HELIUM=0

for arg in "$@"; do
    case "$arg" in
        --no-deps) INSTALL_DEPS=0 ;;
        -y|--yes)  AUTO_YES=1 ;;
        -h|--help)
            echo "Arcfire — Material Design 3 Desktop Installer for Wayfire"
            echo "Usage: ./install.sh [--no-deps] [--yes]"
            echo "  --no-deps   Copy configs & scripts only (skip installing packages)"
            echo "  -y, --yes   Non-interactive install (accept defaults)"
            exit 0
            ;;
    esac
done

info() { printf '\033[1;35m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[OK]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[WARN]\033[0m %s\n' "$*"; }

printf '\033[1;35m'
cat <<'BANNER'
    ___               _____
   /   |  ________   / __(_)_______
  / /| | / ___/ __ \/ /_/ / ___/ _ \
 / ___ |/ /  / /_/ / __/ / /  /  __/
/_/  |_/_/   \____/_/ /_/_/   \___/
  Material Design 3 Desktop for Wayfire
BANNER
printf '\033[0m\n'

# -----------------------------------------------------------------------------
# 0. Preflight: sudo must exist and work (it is NOT part of a fresh Arch "base")
# -----------------------------------------------------------------------------
preflight() {
    if ! command -v sudo >/dev/null 2>&1; then
        printf '\033[1;31m[ERROR]\033[0m sudo is not installed.\n'
        cat <<'MSG'
On a fresh Arch install, sudo is missing. Fix it once as root:

    su -
    pacman -S --needed sudo
    EDITOR=nano visudo        # uncomment:  %wheel ALL=(ALL:ALL) ALL
    usermod -aG wheel YOUR_USERNAME
    exit                      # then log out and back in, and re-run ./install.sh
MSG
        exit 1
    fi
    info "Checking sudo access (you may be asked for your password)..."
    if ! sudo -v; then
        printf '\033[1;31m[ERROR]\033[0m This user cannot use sudo (is it in the wheel group and enabled in sudoers?).\n'
        exit 1
    fi
    if command -v curl >/dev/null 2>&1 && ! curl -fsS --max-time 8 -o /dev/null https://archlinux.org 2>/dev/null; then
        warn "No internet connection detected. Package installation will fail until you are online."
    fi
}

has_vectorator() {
    find /usr/lib/wayfire /usr/lib64/wayfire "$HOME/.local/share/wayfire" -name "libvectorator.so" 2>/dev/null | grep -q .
}

# Window-decoration plugin (formerly "vecdecor", now "vectorator"). Built from source.
install_vectorator() {
    if has_vectorator; then
        ok "vectorator plugin already installed."
        return 0
    fi
    command -v wayfire >/dev/null 2>&1 || { warn "wayfire not found; skipping vectorator."; return 0; }

    local wf_ver branch tmp
    wf_ver="$(pkgconf --modversion wayfire 2>/dev/null || true)"
    case "$wf_ver" in
        0.10.*) branch="wayfire-0.10" ;;
        0.11.*) branch="main" ;;
        *)
            warn "Wayfire '${wf_ver:-unknown}' is not supported by vectorator (needs 0.10.x or 0.11.x)."
            warn "Falling back to Wayfire's built-in 'decoration' plugin."
            return 0
            ;;
    esac

    info "Building vectorator ($branch) for Wayfire $wf_ver..."
    tmp="$(mktemp -d)"
    if git clone --depth 1 --branch "$branch" https://github.com/wimpysworld/vectorator.git "$tmp/src" \
        && meson setup "$tmp/build" "$tmp/src" --prefix=/usr --buildtype=release \
        && ninja -C "$tmp/build" \
        && sudo ninja -C "$tmp/build" install; then
        ok "vectorator installed."
    else
        warn "vectorator build failed; falling back to the built-in 'decoration' plugin."
    fi
    rm -rf "$tmp"
}

# -----------------------------------------------------------------------------
# 1. Automatic Dependency Installation
# -----------------------------------------------------------------------------
install_dependencies() {
    if command -v pacman >/dev/null 2>&1; then
        info "Detected Arch-based Linux — installing Arcfire dependencies via pacman..."
        local pkgs=(
            base-devel pkgconf meson ninja git cmake glm librsvg cairo pango wayland-protocols
            mesa xorg-xwayland adwaita-cursors libinput
            grim slurp wl-clipboard cliphist brightnessctl
            pipewire pipewire-pulse pipewire-alsa wireplumber pavucontrol
            networkmanager bluez bluez-utils polkit-gnome
            python python-gobject python-cairo gtk4 libadwaita gtk4-layer-shell
            libnotify curl xdg-utils
            xdg-desktop-portal xdg-desktop-portal-gtk xdg-desktop-portal-wlr
            papirus-icon-theme ttf-roboto ttf-jetbrains-mono-nerd
            noto-fonts noto-fonts-emoji dconf qt6-wayland firefox
        )

        # Persian font (if available in the enabled repos)
        pacman -Si ttf-vazirmatn >/dev/null 2>&1 && pkgs+=(ttf-vazirmatn)

        # Skip binaries already installed (prevents conflicts with wayfire-git, waybar-git, etc.)
        local bin_pkg bin pkg
        for bin_pkg in wayfire:wayfire waybar:waybar mako:mako hyprlock:hyprlock swayidle:swayidle foot:foot nautilus:nautilus fuzzel:fuzzel btop:btop wlsunset:wlsunset; do
            bin="${bin_pkg%%:*}"
            pkg="${bin_pkg##*:}"
            command -v "$bin" >/dev/null 2>&1 || pkgs+=("$pkg")
        done

        # Wallpaper manager (use official repo if available, otherwise fall back to AUR)
        local need_awww_aur=0
        if ! command -v awww >/dev/null 2>&1 && ! command -v swww >/dev/null 2>&1; then
            if pacman -Si awww >/dev/null 2>&1; then
                pkgs+=(awww)
            else
                need_awww_aur=1
            fi
        fi

        sudo pacman -Syu --needed --noconfirm "${pkgs[@]}"

        # Detect or bootstrap AUR helper (paru or yay-bin)
        local aur=""
        local aur_flags=(--needed --noconfirm)
        if command -v paru >/dev/null 2>&1; then
            aur="paru"
            aur_flags+=(--skipreview)
        elif command -v yay >/dev/null 2>&1; then
            aur="yay"
        else
            info "No AUR helper found — installing yay-bin..."
            local tmp_yay
            tmp_yay="$(mktemp -d)"
            if git clone https://aur.archlinux.org/yay-bin.git "$tmp_yay" && \
               (cd "$tmp_yay" && makepkg -si --noconfirm); then
                aur="yay"
                ok "yay-bin installed."
            else
                warn "Could not build yay-bin."
            fi
            rm -rf "$tmp_yay"
        fi

        if [ -n "$aur" ]; then
            if ! command -v eww >/dev/null 2>&1; then
                info "Installing eww from AUR via $aur..."
                "$aur" -S "${aur_flags[@]}" eww || warn "eww install failed; install it manually."
            fi

            if [ "$need_awww_aur" -eq 1 ]; then
                info "Installing awww from AUR via $aur..."
                "$aur" -S "${aur_flags[@]}" awww || warn "awww install failed; install it manually."
            fi

            if [ "$AUTO_YES" -eq 0 ] && ! command -v helium-browser >/dev/null 2>&1; then
                read -rp "Install helium-browser-bin from AUR as default browser? [y/N] " ans
                if [[ "${ans,,}" == "y" ]]; then
                    "$aur" -S "${aur_flags[@]}" helium-browser-bin && USE_HELIUM=1 || true
                fi
            fi
        else
            warn "No AUR helper available — please install 'eww' (and 'awww') manually."
        fi

        install_vectorator

    elif command -v dnf >/dev/null 2>&1; then
        info "Detected Fedora — installing Arcfire dependencies via dnf..."
        sudo dnf install -y \
            pkgconf-pkg-config meson ninja-build git gcc-c++ cmake glm-devel librsvg2-devel cairo-devel pango-devel wayland-protocols-devel \
            mesa-dri-drivers xorg-x11-server-Xwayland adwaita-cursor-theme \
            wayfire waybar mako swaybg swayidle foot nautilus fuzzel \
            grim slurp wl-clipboard brightnessctl wireplumber \
            pavucontrol btop wlsunset NetworkManager bluez \
            python3 python3-gobject python3-cairo gtk4 libadwaita gtk4-layer-shell \
            libnotify curl xdg-utils \
            xdg-desktop-portal xdg-desktop-portal-gtk xdg-desktop-portal-wlr \
            papirus-icon-theme google-roboto-fonts
        warn "On Fedora, install 'eww', 'hyprlock', 'awww' (optional animated wallpapers), and JetBrainsMono Nerd Font from COPR or source."

    elif command -v apt >/dev/null 2>&1; then
        info "Detected Debian/Ubuntu — installing Arcfire dependencies via apt..."
        sudo apt update
        sudo apt install -y \
            pkg-config meson ninja-build git build-essential cmake libglm-dev librsvg2-dev libcairo2-dev libpango1.0-dev wayland-protocols \
            libgl1-mesa-dri xwayland adwaita-icon-theme \
            wayfire waybar mako-notifier swaybg swayidle foot nautilus fuzzel \
            grim slurp wl-clipboard brightnessctl wireplumber \
            pavucontrol btop wlsunset network-manager bluez \
            python3 python3-gi python3-cairo gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gtk4layershell-1.0 \
            libnotify-bin curl xdg-utils \
            xdg-desktop-portal xdg-desktop-portal-gtk xdg-desktop-portal-wlr \
            papirus-icon-theme fonts-roboto
        warn "On Debian/Ubuntu, install 'eww', 'hyprlock', 'awww' (optional animated wallpapers), and JetBrainsMono Nerd Font manually."

    else
        warn "Unknown package manager — skipping automatic package installation."
    fi

    command -v helium-browser >/dev/null 2>&1 && USE_HELIUM=1 || true
}

preflight
[ "$INSTALL_DEPS" -eq 1 ] && install_dependencies

# -----------------------------------------------------------------------------
# 2. Backup Existing User Configs
# -----------------------------------------------------------------------------
MARKER="$HOME/.config/.arcfire-installed"
if [ -f "$MARKER" ]; then
    BACKUP_DIR="$(cat "$MARKER")"
    info "Existing Arcfire install found - keeping the original backup: $BACKUP_DIR"
else
    info "Backing up any existing configs to $BACKUP_DIR..."
    mkdir -p "$BACKUP_DIR" "$HOME/.config"
    for item in wayfire.ini wayfire waybar eww mako hypr/hyprlock.conf foot fuzzel gtk-4.0/gtk.css xkb/symbols/ir_win xdg-desktop-portal; do
        if [ -e "$HOME/.config/$item" ]; then
            mkdir -p "$BACKUP_DIR/$(dirname "$item")"
            cp -a "$HOME/.config/$item" "$BACKUP_DIR/$item"
        fi
    done
    printf '%s\n' "$BACKUP_DIR" > "$MARKER"
fi

# -----------------------------------------------------------------------------
# 3. Deploy All Configs & Expand __HOME__ -> $HOME
# -----------------------------------------------------------------------------
info "Deploying Arcfire configs & scripts..."
mkdir -p "$HOME/.config"/{wayfire/scripts,waybar/menus,eww/scripts,mako,hypr,foot,fuzzel,gtk-4.0,xkb/symbols,xdg-desktop-portal}
mkdir -p "$HOME/.local/share/applications" "$HOME/.cache" "$HOME/Pictures/Wallpapers" "$HOME/Pictures/Screenshots"

cp -rf "$CFG_SRC/wayfire.ini" "$HOME/.config/wayfire.ini"
cp -rf "$CFG_SRC/wayfire/scripts/"* "$HOME/.config/wayfire/scripts/" 2>/dev/null || true
cp -rf "$CFG_SRC/waybar/"* "$HOME/.config/waybar/" 2>/dev/null || true
cp -rf "$CFG_SRC/eww/"* "$HOME/.config/eww/" 2>/dev/null || true
cp -rf "$CFG_SRC/mako/config" "$HOME/.config/mako/config" 2>/dev/null || true
cp -rf "$CFG_SRC/hypr/hyprlock.conf" "$HOME/.config/hypr/hyprlock.conf" 2>/dev/null || true
cp -rf "$CFG_SRC/foot/foot.ini" "$HOME/.config/foot/foot.ini" 2>/dev/null || true
cp -rf "$CFG_SRC/fuzzel/fuzzel.ini" "$HOME/.config/fuzzel/fuzzel.ini" 2>/dev/null || true
cp -rf "$CFG_SRC/gtk-4.0/gtk.css" "$HOME/.config/gtk-4.0/gtk.css" 2>/dev/null || true
cp -rf "$CFG_SRC/xkb/symbols/ir_win" "$HOME/.config/xkb/symbols/ir_win" 2>/dev/null || true
cp -rf "$CFG_SRC/xdg-desktop-portal/wayfire-portals.conf" "$HOME/.config/xdg-desktop-portal/wayfire-portals.conf" 2>/dev/null || true
cp -f  "$HOME/.config/xdg-desktop-portal/wayfire-portals.conf" "$HOME/.config/xdg-desktop-portal/portals.conf" 2>/dev/null || true
cp -rf "$CFG_SRC/applications/wayfire-settings.desktop" "$HOME/.local/share/applications/wayfire-settings.desktop" 2>/dev/null || true

# Expand portable __HOME__ placeholder to installing user's $HOME
for target in \
    "$HOME/.config/wayfire.ini" \
    "$HOME/.config/wayfire/scripts" \
    "$HOME/.config/waybar" \
    "$HOME/.config/eww" \
    "$HOME/.config/hypr/hyprlock.conf" \
    "$HOME/.local/share/applications/wayfire-settings.desktop"; do
    [ -e "$target" ] && find "$target" -type f -exec sed -i "s|__HOME__|$HOME|g" {} +
done

# Fall back to Wayfire's built-in decorator if vectorator is not available
if ! has_vectorator; then
    warn "vectorator plugin not found - using Wayfire's built-in 'decoration' plugin instead."
    sed -i -E 's/^([[:space:]]*)vectorator \\$/\1decoration \\/' "$HOME/.config/wayfire.ini"
fi

# Fallback browser to firefox if helium-browser is not installed on target machine
if [ "$USE_HELIUM" -eq 0 ] && ! command -v helium-browser >/dev/null 2>&1; then
    if command -v firefox >/dev/null 2>&1 && [ -f "$HOME/.config/wayfire/scripts/workspace-utils.sh" ]; then
        sed -i 's/helium-browser/firefox/g' "$HOME/.config/wayfire/scripts/workspace-utils.sh"
        info "helium-browser not installed; defaulted browser to firefox (editable in Settings)."
    fi
fi

# Make all scripts executable
chmod +x "$HOME/.config/wayfire/scripts/"*.sh "$HOME/.config/wayfire/scripts/"*.py 2>/dev/null || true
chmod +x "$HOME/.config/eww/scripts/"*.sh "$HOME/.config/eww/scripts/"*.py 2>/dev/null || true

# -----------------------------------------------------------------------------
# 4. Generate a Material Design 3 Starter Wallpaper if Wallpapers Folder Is Empty
# -----------------------------------------------------------------------------
if [ -z "$(find "$HOME/Pictures/Wallpapers" -maxdepth 2 -type f 2>/dev/null | head -n1)" ]; then
    info "Generating default Arcfire Material Design 3 starter wallpaper..."
    python3 - <<'PY' 2>/dev/null || true
import cairo, os
w, h = 1920, 1080
surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
cr = cairo.Context(surf)
bg = cairo.LinearGradient(0, 0, w, h)
bg.add_color_stop_rgb(0.0, 0.08, 0.07, 0.11)
bg.add_color_stop_rgb(0.5, 0.15, 0.11, 0.24)
bg.add_color_stop_rgb(1.0, 0.06, 0.08, 0.14)
cr.set_source(bg); cr.paint()
for cx, cy, r, col in [
    (w*0.22, h*0.28, 420, (0.82, 0.74, 1.0, 0.16)),
    (w*0.78, h*0.72, 480, (0.94, 0.72, 0.78, 0.14)),
    (w*0.62, h*0.25, 360, (0.31, 0.22, 0.55, 0.22)),
]:
    g = cairo.RadialGradient(cx, cy, 10, cx, cy, r)
    g.add_color_stop_rgba(0, *col)
    g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
    cr.set_source(g); cr.arc(cx, cy, r, 0, 6.2832); cr.fill()
surf.write_to_png(os.path.expanduser("~/Pictures/Wallpapers/arcfire-material-night.png"))
PY
fi

# -----------------------------------------------------------------------------
# 5. Install arcfire-session Launcher (VM-Safe Cursors) & Wayland Session Entry
# -----------------------------------------------------------------------------
info "Installing arcfire-session launcher & Wayland session entry..."
sudo tee /usr/local/bin/arcfire-session >/dev/null <<'SESSION'
#!/usr/bin/env bash
export XDG_CURRENT_DESKTOP=Wayfire
export XDG_SESSION_DESKTOP=Wayfire
export XDG_SESSION_TYPE=wayland
export XCURSOR_THEME="${XCURSOR_THEME:-Adwaita}"
export XCURSOR_SIZE="${XCURSOR_SIZE:-24}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-wayland;xcb}"
export ELECTRON_OZONE_PLATFORM_HINT="${ELECTRON_OZONE_PLATFORM_HINT:-auto}"
export MOZ_ENABLE_WAYLAND=1

# Automatically fix invisible mouse cursors inside VMs (VirtualBox/QEMU/VMware)
if command -v systemd-detect-virt >/dev/null 2>&1 && systemd-detect-virt --quiet; then
    export WLR_NO_HARDWARE_CURSORS=1
fi

# Started from a bare TTY without a D-Bus session? Provide one.
if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ] && command -v dbus-run-session >/dev/null 2>&1; then
    exec dbus-run-session -- wayfire "$@"
fi
exec wayfire "$@"
SESSION
sudo chmod +x /usr/local/bin/arcfire-session

sudo mkdir -p /usr/share/wayland-sessions
sudo tee /usr/share/wayland-sessions/arcfire.desktop >/dev/null <<'DESKTOP'
[Desktop Entry]
Name=Arcfire
Comment=Arcfire Material Design 3 Desktop (Wayfire)
Exec=/usr/local/bin/arcfire-session
Type=Application
DESKTOP

# -----------------------------------------------------------------------------
# 6. Apply GTK Material Dark Theme, Papirus Icons, Cursors & Services
# -----------------------------------------------------------------------------
info "Applying Material Dark GTK theme, Papirus-Dark icons & services..."
if command -v gsettings >/dev/null 2>&1; then
    apply_gsettings() {
        gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark'
        gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Dark'
        gsettings set org.gnome.desktop.interface cursor-theme 'Adwaita'
        gsettings set org.gnome.desktop.interface font-name 'Roboto 11'
    }
    if [ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]; then
        apply_gsettings 2>/dev/null || true
    elif command -v dbus-run-session >/dev/null 2>&1; then
        dbus-run-session -- bash -c "$(declare -f apply_gsettings); apply_gsettings" 2>/dev/null || true
    fi
fi

if command -v systemctl >/dev/null 2>&1; then
    if systemctl is-active --quiet systemd-networkd 2>/dev/null || systemctl is-active --quiet iwd 2>/dev/null; then
        warn "systemd-networkd or iwd is active - NOT enabling NetworkManager automatically (it would conflict)."
        warn "Switch manually when ready:  sudo systemctl disable --now systemd-networkd iwd && sudo systemctl enable --now NetworkManager"
    else
        sudo systemctl enable --now NetworkManager 2>/dev/null || true
    fi
    sudo systemctl enable --now bluetooth 2>/dev/null || true
fi

echo ""
missing=()
for c in wayfire waybar eww mako foot fuzzel hyprlock swayidle nmcli wpctl; do
    command -v "$c" >/dev/null 2>&1 || missing+=("$c")
done
command -v awww >/dev/null 2>&1 || command -v swww >/dev/null 2>&1 || command -v swaybg >/dev/null 2>&1 || missing+=("awww/swww/swaybg")
if [ "${#missing[@]}" -gt 0 ]; then
    warn "Config files were deployed, but these required programs are still missing: ${missing[*]}"
    warn "Parts of the desktop (bar, dock, control center, lock screen...) will not work until you install them."
else
    ok "Arcfire installed successfully!"
fi
info "Backup of previous configs: $BACKUP_DIR"
info "Start from TTY by running:  arcfire-session"
info "Or select 'Arcfire' in your login manager (SDDM / GDM / Ly / Greetd)."
