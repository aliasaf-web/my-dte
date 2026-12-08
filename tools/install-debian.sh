#!/bin/sh
# Install the real my-dte Wayland session on a minimal Debian 13 system.
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this installer as root (for example, from a root shell)." >&2
    exit 1
fi
if [ ! -r /etc/os-release ]; then
    echo "Cannot identify this operating system." >&2
    exit 1
fi
. /etc/os-release
if [ "${ID:-}" != debian ] || [ "${VERSION_ID:-}" != 13 ]; then
    echo "my-dte currently targets Debian 13 (Trixie); detected ${PRETTY_NAME:-unknown}." >&2
    exit 1
fi

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ ! -d "$ROOT/src/my_dte" ] || [ ! -f "$ROOT/tools/my-dte-shell" ]; then
    echo "Run this script from a complete my-dte checkout." >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
# This installer uses systemd units for greetd, NetworkManager, and graphical
# boot. Minimal installs can omit systemd-sysv; bootstrap it before any
# systemctl calls and require a reboot if it becomes PID 1 only on next boot.
if ! command -v systemctl >/dev/null 2>&1 || \
    [ "$(cat /proc/1/comm 2>/dev/null || true)" != systemd ]; then
    apt-get update
    apt-get install -y systemd systemd-sysv
    if [ "$(cat /proc/1/comm 2>/dev/null || true)" != systemd ]; then
        echo "systemd is installed. Reboot, then run this installer again." >&2
        exit 0
    fi
fi
# Avoid a package post-install starting the login greeter before its my-dte
# configuration is in place; restore the service even if APT fails.
GREETER_MASKED=0
if ! dpkg-query -W -f='${db:Status-Status}' greetd 2>/dev/null | grep -qx installed; then
    systemctl mask --runtime greetd.service
    GREETER_MASKED=1
fi
restore_greeter_service() {
    if [ "$GREETER_MASKED" -eq 1 ]; then
        systemctl unmask --runtime greetd.service || true
    fi
}
trap restore_greeter_service EXIT HUP INT TERM

apt-get update
apt-get install -y --no-install-recommends \
    labwc \
    python3 python3-gi gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0 \
    dbus-user-session network-manager nm-connection-editor \
    pipewire-audio pipewire-pulse wireplumber \
    foot thunar firefox-esr \
    mako-notifier swaylock swayidle swaybg \
    brightnessctl wtype grim slurp \
    xdg-desktop-portal xdg-desktop-portal-wlr xdg-desktop-portal-gtk \
    polkitd lxqt-policykit pavucontrol wdisplays \
    bluez blueman libnotify-bin \
    systemd systemd-sysv \
    greetd gtkgreet \
    fonts-dejavu-core

install -d -m 0755 /usr/lib/my-dte /usr/bin /usr/share/wayland-sessions \
    /usr/share/applications /usr/share/my-dte/labwc /usr/share/xdg-desktop-portal \
    /etc/greetd /etc/greetd/xdg/labwc
cp -R "$ROOT/src/my_dte" /usr/lib/my-dte/
install -m 0755 "$ROOT/tools/my-dte-shell" /usr/bin/my-dte-shell
install -m 0755 "$ROOT/tools/my-dte-session" /usr/bin/my-dte-session
install -m 0755 "$ROOT/tools/my-dte-user-setup" /usr/bin/my-dte-user-setup
install -m 0755 "$ROOT/tools/my-dte-greeter" /usr/bin/my-dte-greeter
install -m 0755 "$ROOT/tools/my-dte-screenshot" /usr/bin/my-dte-screenshot
install -m 0755 "$ROOT/tools/share/greetd/xdg/labwc/autostart" /etc/greetd/xdg/labwc/autostart
install -m 0644 "$ROOT/tools/share/wayland-sessions/my-dte.desktop" /usr/share/wayland-sessions/my-dte.desktop
install -m 0644 "$ROOT/tools/share/applications/my-dte-settings.desktop" /usr/share/applications/my-dte-settings.desktop
install -m 0755 "$ROOT/tools/share/labwc/autostart" /usr/share/my-dte/labwc/autostart
install -m 0644 "$ROOT/tools/share/labwc/rc.xml" /usr/share/my-dte/labwc/rc.xml
install -m 0644 "$ROOT/tools/share/xdg-desktop-portal/mydte-portals.conf" \
    /usr/share/xdg-desktop-portal/mydte-portals.conf
if [ ! -e /etc/greetd/config.toml ] || \
    grep -Eq '^[[:space:]]*command[[:space:]]*=[[:space:]]*"agreety --cmd /bin/sh"' /etc/greetd/config.toml; then
    install -m 0644 "$ROOT/tools/share/greetd/config.toml" /etc/greetd/config.toml
else
    echo "Keeping existing /etc/greetd/config.toml; review it if you want greetd to start my-dte."
fi

if [ "$GREETER_MASKED" -eq 1 ]; then
    systemctl unmask --runtime greetd.service
    GREETER_MASKED=0
fi
systemctl enable --now NetworkManager.service
systemctl enable greetd.service
systemctl set-default graphical.target
printf '\nmy-dte is installed. Reboot to start the graphical login and desktop.\n'
printf 'A TTY fallback is available: log in and run my-dte-session.\n'
