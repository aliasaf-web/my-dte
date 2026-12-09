# my-dte

**my-dte** is an original, minimal Wayland desktop environment for Debian 13 (Trixie). It is a real Linux session: greetd provides login, `labwc` provides the Wayland compositor/window management, and my-dte supplies its own GTK4 panel, launcher, system controls, defaults, and session integration.

It does **not** reproduce KDE, GNOME, or another desktop's shell or visual design. It reuses ordinary Debian components and protocols instead of replacing system services or inventing a private stack. `labwc` is used as the compositor, not presented as a my-dte shell.

## Install on a minimal Debian 13 system

Install Debian 13 with network access, log in to a TTY, become root (for example with `su -`), clone this repository, then run the installer from the checkout:

```sh
./tools/install-debian.sh
```

The installer checks that the host is Debian 13, installs the required Debian packages, installs the my-dte session and defaults, enables NetworkManager and greetd, and selects graphical boot. After reboot, greetd shows a graphical GTK login screen; after authentication it starts the my-dte Wayland session under labwc. The login screen runs in Cage and does not require an X11 server. Reboot and sign in. my-dte's first-login helper seeds only missing per-user labwc files and leaves existing user settings untouched; custom greetd configuration is also preserved. It does not erase your existing desktop or user data.

The installer is intentionally Debian-specific. It uses Debian's APT packages and system services rather than downloading opaque binaries. The script needs a working network connection and root privileges. It installs greetd, gtkgreet, Cage, and labwc. Cage hosts the graphical login screen; after authentication, greetd starts labwc for the user. No X11 server is needed. Existing custom greetd settings are preserved and may need a manual session command.

For a native binary package, install the build tools and run `dpkg-buildpackage -us -uc -b` from the checkout. The Debian package installs the desktop components; use the checked installer above for first-time login-manager and NetworkManager integration.

## What is included

- Original full-width top panel and keyboard-search application launcher.
- Wayland session with four workspaces; click the panel numbers or use **Super+1–4**. **Super+Shift+1–4** moves a window. **Super+Space** opens search, **Super+Enter** opens the terminal, and **Super+Q** closes a window.
- NetworkManager-backed Wi-Fi controls: radio toggle, scan, and connect to open or password-protected networks.
- PipeWire/WirePlumber audio controls, output volume and mute, plus Debian's audio mixer.
- Battery status on battery-equipped devices; brightness control only when a backlight is detected; Bluetooth controls when a controller is present.
- Clock, date, notification daemon, settings shortcuts, file manager, terminal, and Firefox ESR.
- Session lock, idle locking, suspend, logout, restart, and shutdown.
- Region screenshot capture with **Super+Print**, desktop portals for file selection/screen capture, and a small default background.
- Four-workspace and common keyboard defaults in the compositor configuration.

The default install uses GTK4 and the GTK4 layer-shell protocol for the panel and launcher. Existing Debian utilities handle hardware-sensitive jobs such as display arrangement and sound mixing. The default package set includes a browser and file manager but no office suite, dock, widget collection, or desktop effects.

## Source provenance

The my-dte shell and installer are first-party project code. The GTK, labwc, greetd, NetworkManager, PipeWire, Wayland, and Debian interfaces they integrate with are cross-referenced in [`docs/SOURCES.md`](docs/SOURCES.md), including the one adapted GTK4 Layer Shell library-load idiom. No other desktop's shell or source tree is vendored. The implementation review, corrections, checks, and remaining validation gaps are recorded in [`docs/AUDIT.md`](docs/AUDIT.md).

## Project layout

- `src/my_dte/` — GTK4 panel, launcher, settings hub, and system-state adapters.
- `tools/share/` — labwc defaults, Wayland session entry, app entry, and portal configuration.
- `tools/install-debian.sh` — checked installer for a minimal Debian 13 host.
- `debian/` — Debian source-package metadata for building a native `.deb`.
- `tests/` — hardware-independent unit and metadata tests.

## Development and checks

Run the platform-independent tests with:

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
```

A graphical run requires Debian's GTK4, PyGObject, GTK4 Layer Shell, labwc, and the system services installed by the script. Use `my-dte-shell --version`, `my-dte-shell --launcher`, or `my-dte-shell --settings` from the installed session.

## Status and limitations

This is the first installable implementation, not a claim that every hardware combination has already been tested. Hardware-specific controls are detected at runtime; integrated laptop hotkeys, unusual Wi-Fi drivers, special displays, and vendor power-management quirks may need follow-up validation on the target machine. Debian-native settings utilities remain the source of truth for monitor and advanced audio configuration. Please report the machine model and relevant logs for issues.

The code and setup are intended to be auditable. Nothing in this repository simulates a desktop in a browser or substitutes screenshots for an operating session.
