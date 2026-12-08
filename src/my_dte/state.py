"""Small, defensive adapters for Debian's existing system services."""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
from dataclasses import dataclass


def command(*args: str, timeout: float = 2.0) -> str:
    """Run a system utility without a shell; return empty output on failure."""
    if not args or not shutil.which(args[0]):
        return ""
    try:
        result = subprocess.run(
            args, check=False, capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


@dataclass(frozen=True)
class Battery:
    percent: int
    charging: bool
    status: str


def battery_state(root: str = "/sys/class/power_supply") -> Battery | None:
    """Read Linux power_supply sysfs; return None on desktops without a battery."""
    for path in sorted(glob.glob(os.path.join(root, "*"))):
        try:
            with open(os.path.join(path, "type"), encoding="ascii") as stream:
                if stream.read().strip() != "Battery":
                    continue
            with open(os.path.join(path, "capacity"), encoding="ascii") as stream:
                percent = max(0, min(100, int(stream.read().strip())))
            with open(os.path.join(path, "status"), encoding="ascii") as stream:
                status = stream.read().strip()
        except (OSError, ValueError):
            continue
        return Battery(percent, status.lower() == "charging", status)
    return None


def wifi_state() -> tuple[bool | None, str]:
    """Return (radio enabled, active SSID) using NetworkManager's CLI."""
    radio = command("nmcli", "-t", "-f", "WIFI", "general")
    enabled = radio.lower() == "enabled" if radio else None
    ssid = command("nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi")
    active = ""
    for line in ssid.splitlines():
        if line.startswith("yes:"):
            active = line[4:].replace(r"\:", ":")
            break
    return enabled, active


def has_bluetooth_controller() -> bool:
    return "Powered:" in command("bluetoothctl", "show")


def brightness_available() -> bool:
    output = command("brightnessctl", "-l")
    return bool(output and "Available devices:" in output and "backlight" in output.lower())


def volume_state() -> tuple[float, bool]:
    output = command("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    if not output:
        return 0.45, False
    try:
        value = float(output.split()[1])
    except (IndexError, ValueError):
        value = 0.45
    return max(0.0, min(1.5, value)), "[MUTED]" in output
