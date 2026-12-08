# Implementation audit

**Date:** 2026-12-07  
**Branch:** `arena/14170056-my-dte`  
**Audit baseline:** `727e75c`  
**Coverage:** source, startup/configuration files, Debian installer metadata, declared runtime dependencies, and first-party tests. Provenance links are maintained in [SOURCES.md](SOURCES.md).

## Results

- **Origin/provenance:** First-party UI, adapters, wrappers, and project configuration are identified in `docs/SOURCES.md`. No KDE/GNOME/other desktop shell code or assets are vendored. The GTK4 Layer Shell library-load ordering is explicitly identified as adapted from its official example; labwc/greetd/NM/GTK usages are linked to their public manuals/APIs.
- **Password handling:** The initial Wi-Fi flow put the passphrase in nmcli's command arguments. The audit replaced that with a mode-0600 temporary password file in `XDG_RUNTIME_DIR`, passed through NetworkManager's documented `passwd-file` interface and deleted after the attempt. CR/LF is rejected to prevent adding extra passwd-file directives. Failed profiles are removed. Enterprise/WEP/WPA3-only networks are handed to Debian's connection editor instead of being treated as WPA-PSK.
- **Locale stability:** Hardware and nmcli status adapters now set `LC_ALL=C` where output is parsed, avoiding failures on localized installations.
- **Main-loop behavior:** One-shot Wi-Fi updates now return `False` from their GLib callbacks; the periodic panel refresh remains periodic. This prevents a one-shot `idle_add` from turning into a busy refresh loop.
- **Launcher correctness:** App discovery uses `Gio.AppInfo.should_show()` so hidden or desktop-restricted launchers are not shown. Search includes generic names. `--version` is checked before GTK display initialization, and launch errors are surfaced through a notification.
- **Battery reporting:** Multiple packs are aggregated by energy/charge when sysfs exposes those values, falling back to the mean reported capacity. Battery and hardware-file parsing have unit coverage.
- **Installer safety:** The installer is Debian-13-only, uses APT rather than downloading executable scripts, runs as root, temporarily masks greetd during dependency installation so its default greeter cannot take over before my-dte configuration is installed, and restores the mask on exit. Existing custom greetd configuration and per-user labwc files are preserved.
- **Greeter/session startup:** The greetd config now uses Debian Trixie's `_greetd` account, and installer detection replaces the package's `agreety` text-shell default instead of preserving it. The greeter uses Cage, which gtkgreet documents as a supported single-app host and which exits when gtkgreet hands off. `my-dte-session` clears greeter-only XDG and compositor connection variables before starting the user's labwc compositor. Session and panel startup errors are written under `~/.local/state/my-dte/` instead of discarded. The installer bootstraps systemd on minimal systems and asks for a reboot before continuing if systemd must become PID 1.
- **Package path review:** The Debian package's Python modules are installed explicitly under `/usr/lib/my-dte/my_dte`, matching the wrapper's `PYTHONPATH`. The checked installer remains the recommended way to configure greetd and NetworkManager on a fresh minimal host.

## Checks run

- Python unit tests: `python3 -m unittest discover -s tests -v`
- Python source parsed with `ast.parse`.
- Shell scripts checked with `sh -n`.
- labwc XML parsed with `xml.etree.ElementTree`.
- greetd TOML parsed with Python's `tomllib`.
- Debian changelog parsed with `dpkg-parsechangelog`.
- `git diff --check`.

## Not verified in this environment

This workspace is Debian 12 and has no PyGObject/GTK4 Layer Shell runtime or Wayland display. Therefore the GTK windows, greetd-to-labwc hand-off, NetworkManager connection sequence, display/audio permissions, and hardware controls have **not** been run end-to-end on Debian 13. The Debian binary package was not built here because the build helper `dh` is not installed. Those are explicit test gaps, not claimed successes.

## Known limitations to address in target-machine testing

- A user who already has `~/.config/labwc/autostart` keeps it; they must add `my-dte-shell` themselves if they want the panel in that customized session.
- A custom `/etc/greetd/config.toml` is preserved, so the administrator must point it at `/usr/bin/my-dte-greeter` if they want my-dte to be the login session.
- NetworkManager may leave devices unmanaged when they are explicitly configured in `/etc/network/interfaces`; the user should review that file on a preconfigured system.
- The minimal hardware settings hub currently exposes network, display, sound, and detected Bluetooth controls; it is not yet a keyboard-layout or appearance editor.
- Mako provides desktop notifications but this version has no notification-history center.
- The panel is one layer-shell surface on the compositor's default output; multi-monitor panel replication and mixed-DPI behavior need hardware validation.
- Wi-Fi password entry directly handles open and WPA/WPA2-PSK networks. Advanced authentication types use `nm-connection-editor`.
- Firmware availability is inherited from the installed Debian repositories and machine configuration; this installer does not guess or install device-specific firmware packages.
