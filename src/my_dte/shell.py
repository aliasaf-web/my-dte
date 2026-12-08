"""Original GTK4 panel and launcher for the my-dte Wayland session.

External API provenance and the one adapted library-load idiom are indexed in
``docs/SOURCES.md``; no upstream desktop shell source is vendored here.
"""

from __future__ import annotations

import ctypes.util
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime

# Load the layer-shell client library before importing GI/GTK so Wayland is
# initialized in the right order (required by gtk4-layer-shell's Python API).
_layer_shell_library = ctypes.util.find_library("gtk4-layer-shell")
if _layer_shell_library:
    from ctypes import CDLL

    CDLL(_layer_shell_library)

import gi

gi.require_version("Gtk4LayerShell", "1.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Gtk4LayerShell  # noqa: E402

from .state import (
    battery_state,
    brightness_available,
    command,
    create_nm_passwd_file,
    has_bluetooth_controller,
    volume_state,
    wifi_state,
)


CSS = b"""
window.my-dte-panel { background: #151922; color: #f2f4f8; }
.my-dte-panel button { color: #f2f4f8; background: transparent; border: 0; border-radius: 8px; padding: 5px 9px; }
.my-dte-panel button:hover { background: #293142; }
.my-dte-panel .brand { color: #a9c7ff; font-weight: 700; }
.my-dte-panel .muted { color: #aab3c2; }
.my-dte-menu, .my-dte-launcher { background: #1c222d; color: #f2f4f8; border: 1px solid #343d4d; border-radius: 12px; padding: 12px; }
.my-dte-launcher entry { background: #252d3a; color: #f2f4f8; border: 1px solid #424d60; border-radius: 8px; padding: 10px; }
.my-dte-menu button, .my-dte-launcher button { color: #f2f4f8; background: #252d3a; border: 0; border-radius: 8px; padding: 8px 10px; }
.my-dte-menu button:hover, .my-dte-launcher button:hover { background: #344156; }
.my-dte-menu scale trough { background: #343d4d; min-height: 6px; border-radius: 6px; }
.my-dte-menu scale highlight { background: #83aaff; border-radius: 6px; }
"""


def install_css() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    display = Gdk.Display.get_default()
    if display:
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )


def run(*args: str) -> None:
    if args and shutil.which(args[0]):
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def button(label: str, tooltip: str, callback) -> Gtk.Button:
    item = Gtk.Button(label=label)
    item.set_tooltip_text(tooltip)
    item.connect("clicked", callback)
    return item


_POPOVERS: dict[int, Gtk.Popover] = {}


def popover_for(anchor: Gtk.Widget, content: Gtk.Widget) -> Gtk.Popover:
    key = id(anchor)
    popover = _POPOVERS.get(key)
    if popover is None:
        popover = Gtk.Popover()
        popover.add_css_class("my-dte-menu")
        popover.set_autohide(True)
        popover.set_parent(anchor)
        _POPOVERS[key] = popover
    popover.set_child(content)
    return popover


class Panel:
    HEIGHT = 38

    def __init__(self) -> None:
        self.window = Gtk.Window()
        self.window.set_title("my-dte panel")
        self.window.add_css_class("my-dte-panel")
        self.window.set_default_size(1, self.HEIGHT)
        Gtk4LayerShell.init_for_window(self.window)
        Gtk4LayerShell.set_namespace(self.window, "my-dte-panel")
        Gtk4LayerShell.set_layer(self.window, Gtk4LayerShell.Layer.TOP)
        Gtk4LayerShell.set_anchor(self.window, Gtk4LayerShell.Edge.TOP, True)
        Gtk4LayerShell.set_anchor(self.window, Gtk4LayerShell.Edge.LEFT, True)
        Gtk4LayerShell.set_anchor(self.window, Gtk4LayerShell.Edge.RIGHT, True)
        Gtk4LayerShell.set_exclusive_zone(self.window, self.HEIGHT)
        Gtk4LayerShell.set_keyboard_mode(
            self.window, Gtk4LayerShell.KeyboardMode.NONE
        )
        self.window.connect("close-request", self.cleanup)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        bar.set_margin_start(10)
        bar.set_margin_end(10)
        self.window.set_child(bar)

        self.launcher = button("◈  Apps", "Open applications", self.open_launcher)
        self.launcher.add_css_class("brand")
        bar.append(self.launcher)

        workspaces = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        workspaces.add_css_class("muted")
        for number in range(1, 5):
            item = Gtk.Button(label=str(number))
            item.set_tooltip_text(f"Switch to workspace {number} (Super+{number})")
            item.connect("clicked", self.switch_workspace, number)
            workspaces.append(item)
        bar.append(workspaces)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        bar.append(spacer)

        self.network_button = button("Wi-Fi", "Network", self.open_network)
        bar.append(self.network_button)

        self.audio_button = button("Sound", "Audio controls", self.open_audio)
        bar.append(self.audio_button)

        self.brightness_button: Gtk.Button | None = None
        if brightness_available():
            self.brightness_button = button("☼", "Screen brightness", self.open_brightness)
            bar.append(self.brightness_button)

        self.bluetooth_button: Gtk.Button | None = None
        if has_bluetooth_controller():
            self.bluetooth_button = button("BT", "Bluetooth", self.open_bluetooth)
            bar.append(self.bluetooth_button)

        self.battery_label = Gtk.Label()
        bar.append(self.battery_label)

        self.settings = button("⚙", "System settings", self.open_settings)
        bar.append(self.settings)
        self.clock = button("", "Date and time", self.open_clock)
        bar.append(self.clock)
        self.power = button("⏻", "Power and session", self.open_power)
        bar.append(self.power)

        self.refresh()
        GLib.timeout_add_seconds(5, self.refresh)
        self.window.present()

    def cleanup(self, *_args) -> bool:
        for popover in _POPOVERS.values():
            if popover.get_parent() is not None:
                popover.unparent()
        _POPOVERS.clear()
        return False

    def switch_workspace(self, _button: Gtk.Button, number: int) -> None:
        # labwc provides no general-purpose IPC; use its configured keyboard
        # bindings through wtype, keeping the compositor as the source of truth.
        if shutil.which("wtype"):
            run("wtype", "-M", "logo", "-k", str(number), "-m", "logo")

    def refresh_once(self) -> bool:
        self.refresh()
        return False

    def refresh(self) -> bool:
        enabled, ssid = wifi_state()
        wired = any(
            line.startswith("ethernet:connected:")
            for line in command(
                "nmcli", "-t", "--escape", "no", "-f", "TYPE,STATE,CONNECTION", "dev", "status"
            ).splitlines()
        )
        if ssid:
            net_text = f"Wi-Fi · {ssid}"
        elif wired:
            net_text = "Ethernet connected"
        elif enabled is None:
            net_text = "Network unavailable"
        elif not enabled:
            net_text = "Wi-Fi off"
        else:
            net_text = "Wi-Fi · not connected"
        self.network_button.set_label("Wi-Fi")
        self.network_button.set_tooltip_text(net_text)

        battery = battery_state()
        if battery is None:
            self.battery_label.set_visible(False)
        else:
            self.battery_label.set_visible(True)
            symbol = "⚡" if battery.charging else "▰"
            self.battery_label.set_text(f"{symbol} {battery.percent}%")
            self.battery_label.set_tooltip_text(battery.status)

        self.clock.set_label(datetime.now().strftime("%a  %H:%M"))
        self.clock.set_tooltip_text(datetime.now().strftime("%A, %d %B %Y"))

        if self.bluetooth_button:
            state = command("bluetoothctl", "show")
            powered = bool(re.search(r"Powered:\s+yes", state))
            self.bluetooth_button.set_label("BT" if powered else "BT off")
            self.bluetooth_button.set_tooltip_text(
                "Bluetooth on" if powered else "Bluetooth off"
            )
        return True

    def open_launcher(self, *_args) -> None:
        Launcher().present()

    def open_settings(self, *_args) -> None:
        Settings()

    def open_network(self, *_args) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        enabled, ssid = wifi_state()
        title = Gtk.Label(label=(f"Connected · {ssid}" if ssid else "Network"))
        title.set_xalign(0)
        box.append(title)
        toggle_label = "Turn Wi-Fi off" if enabled else "Turn Wi-Fi on"
        toggle = Gtk.Button(label=toggle_label)
        toggle.connect("clicked", self.toggle_wifi)
        box.append(toggle)
        heading = Gtk.Label(label="Available networks")
        heading.set_xalign(0)
        box.append(heading)
        networks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scroller = Gtk.ScrolledWindow()
        scroller.set_min_content_height(60)
        scroller.set_max_content_height(220)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_child(networks)
        box.append(scroller)
        networks.append(Gtk.Label(label="Scanning for networks…"))
        popover = popover_for(self.network_button, box)
        popover.popup()
        try:
            process = subprocess.Popen(
                ["nmcli", "-t", "--escape", "no", "-f", "SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "yes"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                env={**os.environ, "LC_ALL": "C"},
            )
        except OSError:
            self.populate_networks(networks, "")
            return
        GLib.timeout_add(250, self.finish_network_scan, process, networks, time.monotonic() + 10)

    def finish_network_scan(
        self, process: subprocess.Popen, container: Gtk.Box, deadline: float
    ) -> bool:
        if process.poll() is None and time.monotonic() < deadline:
            return True
        if process.poll() is None:
            try:
                process.kill()
                process.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                pass
        output = process.stdout.read() if process.stdout and process.poll() is not None else ""
        self.populate_networks(container, output)
        return False

    def populate_networks(self, container: Gtk.Box, scan: str) -> None:
        child = container.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            container.remove(child)
            child = next_child
        found: set[str] = set()
        for line in scan.splitlines():
            parts = line.rsplit(":", 2)
            if len(parts) != 3:
                continue
            name, signal, security = (part.strip() for part in parts)
            if not name or name in found:
                continue
            found.add(name)
            row = Gtk.Button(label=f"{name}   {signal}%")
            row.set_halign(Gtk.Align.FILL)
            row.set_tooltip_text(security or "Open network")
            row.connect("clicked", self.connect_wifi, name, security)
            container.append(row)
        if not found:
            empty = Gtk.Label(label="No networks found. Check that Wi-Fi is on.")
            empty.set_wrap(True)
            container.append(empty)

    def connect_wifi(self, _button: Gtk.Button, ssid: str, security: str) -> None:
        if not security:
            run("nmcli", "dev", "wifi", "connect", ssid)
            GLib.timeout_add_seconds(2, self.refresh_once)
            return
        if any(token in security.upper() for token in ("802.1X", "EAP", "WEP", "WPA3", "SAE")):
            run("nm-connection-editor")
            run("notify-send", "Wi-Fi", "Use Network settings for enterprise, WEP, or WPA3 security.")
            return
        dialog = Gtk.Dialog(title=f"Connect to {ssid}", transient_for=self.window, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Connect", Gtk.ResponseType.ACCEPT)
        entry = Gtk.PasswordEntry()
        entry.set_show_peek_icon(True)
        entry.set_placeholder_text("Wi-Fi password")
        area = dialog.get_content_area()
        area.set_spacing(8)
        area.set_margin_top(12)
        area.set_margin_bottom(12)
        area.set_margin_start(12)
        area.set_margin_end(12)
        area.append(Gtk.Label(label=f"Password for {ssid}"))
        area.append(entry)

        def response(_dialog: Gtk.Dialog, result: int) -> None:
            if result == Gtk.ResponseType.ACCEPT and entry.get_text():
                password = entry.get_text()
                threading.Thread(
                    target=self.connect_secure_wifi, args=(ssid, password), daemon=True
                ).start()
            dialog.destroy()

        dialog.connect("response", response)
        dialog.present()

    def connect_secure_wifi(self, ssid: str, password: str) -> None:
        """Connect without putting the Wi-Fi secret in nmcli's argument list."""
        connection_id = f"my-dte-{uuid.uuid4().hex}"
        secret_file = ""
        connected = False
        env = {**os.environ, "LC_ALL": "C"}

        def delete_profile() -> None:
            try:
                subprocess.run(
                    ["nmcli", "connection", "delete", "id", connection_id],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    env=env,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass

        try:
            runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
            if not runtime_dir:
                raise OSError("XDG_RUNTIME_DIR is not set")
            secret_file = create_nm_passwd_file(password, runtime_dir)
            added = subprocess.run(
                [
                    "nmcli", "connection", "add", "type", "wifi", "ifname", "*",
                    "con-name", connection_id, "ssid", ssid,
                    "wifi-sec.key-mgmt", "wpa-psk",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
                env=env,
            )
            connected = False
            if added.returncode == 0:
                result = subprocess.run(
                    ["nmcli", "connection", "up", "id", connection_id, "passwd-file", secret_file],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    env=env,
                )
                connected = result.returncode == 0
                if not connected:
                    delete_profile()
        except (OSError, subprocess.TimeoutExpired):
            connected = False
            delete_profile()
        finally:
            try:
                os.unlink(secret_file)
            except FileNotFoundError:
                pass
        GLib.idle_add(self.refresh_once)
        GLib.idle_add(
            lambda: run(
                "notify-send", "Wi-Fi", f"{'Connected to' if connected else 'Could not connect to'} {ssid}"
            ) or False
        )

    def toggle_wifi(self, *_args) -> None:
        enabled, _ = wifi_state()
        if enabled is not None:
            run("nmcli", "radio", "wifi", "off" if enabled else "on")
        GLib.timeout_add(500, self.refresh_once)

    def open_audio(self, *_args) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(240, -1)
        title = Gtk.Label(label="Output volume")
        title.set_xalign(0)
        box.append(title)
        value, muted = volume_state()
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1.5, 0.02)
        scale.set_value(value)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.connect("value-changed", self.set_volume)
        box.append(scale)
        mute = Gtk.Button(label="Unmute" if muted else "Mute")
        mute.connect("clicked", lambda *_: run("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"))
        box.append(mute)
        settings = Gtk.Button(label="Sound settings…")
        settings.connect("clicked", lambda *_: run("pavucontrol"))
        box.append(settings)
        popover_for(self.audio_button, box).popup()

    @staticmethod
    def set_volume(scale: Gtk.Scale) -> None:
        run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{scale.get_value():.2f}")

    def open_brightness(self, *_args) -> None:
        if not self.brightness_button:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_size_request(220, -1)
        title = Gtk.Label(label="Screen brightness")
        title.set_xalign(0)
        box.append(title)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        current = command("brightnessctl", "-m")
        try:
            scale.set_value(float(current.split(",")[3].rstrip("%")))
        except (IndexError, ValueError):
            scale.set_value(65)
        scale.connect("value-changed", lambda widget: run("brightnessctl", "set", f"{int(widget.get_value())}%"))
        box.append(scale)
        popover_for(self.brightness_button, box).popup()

    def open_bluetooth(self, *_args) -> None:
        if not self.bluetooth_button:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        state = command("bluetoothctl", "show")
        powered = bool(re.search(r"Powered:\s+yes", state))
        toggle = Gtk.Button(label="Turn Bluetooth off" if powered else "Turn Bluetooth on")
        toggle.connect("clicked", lambda *_: run("bluetoothctl", "power", "off" if powered else "on"))
        box.append(toggle)
        manager = Gtk.Button(label="Bluetooth devices…")
        manager.connect("clicked", lambda *_: run("blueman-manager"))
        box.append(manager)
        popover_for(self.bluetooth_button, box).popup()

    def open_clock(self, *_args) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        box.append(Gtk.Label(label=datetime.now().strftime("%A, %d %B %Y")))
        box.append(Gtk.Label(label=datetime.now().strftime("%H:%M:%S")))
        popover_for(self.clock, box).popup()

    def open_power(self, *_args) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        for label, callback in (
            ("Lock", lambda: run("swaylock", "-f")),
            ("Suspend", lambda: run("systemctl", "suspend")),
            ("Log out", lambda: self.confirm_power("Log out", self.logout)),
            ("Restart", lambda: self.confirm_power("Restart", lambda: run("systemctl", "reboot"))),
            ("Shut down", lambda: self.confirm_power("Shut down", lambda: run("systemctl", "poweroff"))),
        ):
            box.append(button(label, label, lambda _button, action=callback: action()))
        popover_for(self.power, box).popup()

    def confirm_power(self, title: str, action) -> None:
        dialog = Gtk.Dialog(title=f"{title}?", transient_for=self.window, modal=True)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button(title, Gtk.ResponseType.ACCEPT)
        message = Gtk.Label(label=f"Are you sure you want to {title.lower()}?")
        message.set_margin_top(18)
        message.set_margin_bottom(18)
        message.set_margin_start(18)
        message.set_margin_end(18)
        dialog.get_content_area().append(message)

        def response(_dialog: Gtk.Dialog, result: int) -> None:
            if result == Gtk.ResponseType.ACCEPT:
                action()
            dialog.destroy()

        dialog.connect("response", response)
        dialog.present()

    @staticmethod
    def logout() -> None:
        session_id = os.environ.get("XDG_SESSION_ID", "")
        if session_id:
            run("loginctl", "terminate-session", session_id)
        else:
            run("labwc", "--exit")


class Launcher:
    def __init__(self) -> None:
        self.window = Gtk.Window()
        self.window.set_title("Applications")
        self.window.set_default_size(620, 520)
        self.window.add_css_class("my-dte-launcher")
        Gtk4LayerShell.init_for_window(self.window)
        Gtk4LayerShell.set_namespace(self.window, "my-dte-launcher")
        Gtk4LayerShell.set_layer(self.window, Gtk4LayerShell.Layer.OVERLAY)
        Gtk4LayerShell.set_anchor(self.window, Gtk4LayerShell.Edge.TOP, True)
        Gtk4LayerShell.set_margin(self.window, Gtk4LayerShell.Edge.TOP, 72)
        Gtk4LayerShell.set_keyboard_mode(self.window, Gtk4LayerShell.KeyboardMode.EXCLUSIVE)
        Gtk4LayerShell.set_exclusive_zone(self.window, -1)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.set_margin_top(18)
        content.set_margin_bottom(14)
        content.set_margin_start(16)
        content.set_margin_end(16)
        self.window.set_child(content)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search applications")
        self.search.connect("search-changed", self.filter_apps)
        self.search.connect("activate", self.activate_first)
        content.append(self.search)

        key_controller = Gtk.EventControllerKey()
        key_controller.connect("key-pressed", self.on_key_pressed)
        self.window.add_controller(key_controller)

        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_vexpand(True)
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        content.append(self.scroller)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.scroller.set_child(self.list_box)
        self.apps = self.read_apps()
        self.visible_apps = self.apps[:80]
        self.render_apps(self.visible_apps)
        self.window.connect("close-request", lambda *_: False)
        self.window.present()
        self.search.grab_focus()

    @staticmethod
    def read_apps() -> list[Gio.DesktopAppInfo]:
        applications = []
        for app in Gio.AppInfo.get_all():
            if not isinstance(app, Gio.DesktopAppInfo):
                continue
            if not app.should_show() or not app.get_display_name():
                continue
            applications.append(app)
        return sorted(applications, key=lambda app: app.get_display_name().casefold())

    def filter_apps(self, entry: Gtk.SearchEntry) -> None:
        query = entry.get_text().strip().casefold()
        filtered = [
            app
            for app in self.apps
            if query in app.get_display_name().casefold()
            or query in (app.get_generic_name() or "").casefold()
        ]
        self.visible_apps = filtered[:80]
        self.render_apps(self.visible_apps)

    def activate_first(self, *_args) -> None:
        if getattr(self, "visible_apps", None):
            self.launch_app(None, self.visible_apps[0])

    def on_key_pressed(self, _controller, keyval, _keycode, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text("")
            else:
                self.window.close()
            return True
        return False

    def render_apps(self, applications: list[Gio.DesktopAppInfo]) -> None:
        child = self.list_box.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            self.list_box.remove(child)
            child = next_child
        if not applications:
            empty = Gtk.Label(label="No matching applications")
            empty.set_margin_top(12)
            self.list_box.append(empty)
            return
        for app in applications:
            row = Gtk.Button()
            row.set_halign(Gtk.Align.FILL)
            row.set_tooltip_text(app.get_description() or app.get_display_name())
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            icon = app.get_icon()
            if icon:
                row_box.append(Gtk.Image.new_from_gicon(icon))
            name = Gtk.Label(label=app.get_display_name())
            name.set_xalign(0)
            name.set_hexpand(True)
            row_box.append(name)
            row.set_child(row_box)
            row.connect("clicked", self.launch_app, app)
            self.list_box.append(row)

    def launch_app(self, _button: Gtk.Button | None, app: Gio.DesktopAppInfo) -> None:
        try:
            app.launch([], None)
        except GLib.Error as error:
            print(f"my-dte: could not launch {app.get_display_name()}: {error}", file=sys.stderr)
            run("notify-send", "Could not launch application", app.get_display_name())
            return
        self.window.close()


class Settings:
    """A small hub that opens Debian-native hardware control utilities."""

    def __init__(self) -> None:
        self.window = Gtk.Window(title="my-dte settings")
        self.window.set_default_size(420, 360)
        self.window.set_resizable(False)
        self.window.add_css_class("my-dte-launcher")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(18)
        box.set_margin_bottom(18)
        box.set_margin_start(18)
        box.set_margin_end(18)
        self.window.set_child(box)
        heading = Gtk.Label(label="System settings")
        heading.add_css_class("title-2")
        heading.set_xalign(0)
        box.append(heading)
        description = Gtk.Label(label="Configure hardware using Debian's native tools.")
        description.set_xalign(0)
        description.add_css_class("muted")
        box.append(description)
        for label, description, executable in (
            ("Network", "Manage Wi-Fi and saved connections", "nm-connection-editor"),
            ("Displays", "Arrange screens and set resolution", "wdisplays"),
            ("Sound", "Choose output devices and adjust sound", "pavucontrol"),
            ("Bluetooth", "Pair and manage Bluetooth devices", "blueman-manager"),
        ):
            if not shutil.which(executable):
                continue
            if label == "Bluetooth" and not has_bluetooth_controller():
                continue
            row = Gtk.Button()
            row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title = Gtk.Label(label=label)
            title.set_xalign(0)
            subtitle = Gtk.Label(label=description)
            subtitle.set_xalign(0)
            subtitle.add_css_class("muted")
            row_box.append(title)
            row_box.append(subtitle)
            row.set_child(row_box)
            row.connect("clicked", lambda _button, command_name=executable: run(command_name))
            box.append(row)
        self.window.present()


def main() -> int:
    if "--version" in sys.argv:
        from . import __version__
        print(f"my-dte {__version__}")
        return 0
    Gtk.init()
    install_css()
    loop = GLib.MainLoop()
    if "--launcher" in sys.argv:
        window = Launcher().window
        window.connect("close-request", lambda *_: (loop.quit(), False)[1])
    elif "--settings" in sys.argv:
        window = Settings().window
        window.connect("close-request", lambda *_: (loop.quit(), False)[1])
    else:
        Panel()
    loop.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
