"""Small, defensive adapters for Debian's existing system services.

The Linux interfaces and CLI formats used here are cross-referenced in
``docs/SOURCES.md``; the adapters themselves are project code.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass


def command(*args: str, timeout: float = 2.0) -> str:
    """Run a system utility without a shell; return empty output on failure."""
    if not args or not shutil.which(args[0]):
        return ""
    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        result = subprocess.run(
            args, check=False, capture_output=True, text=True, timeout=timeout, env=env
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def create_nm_passwd_file(password: str, runtime_dir: str) -> str:
    """Create an owner-only nmcli secret file; caller must unlink the returned path."""
    if "\n" in password or "\r" in password:
        raise ValueError("Wi-Fi passwords cannot contain line breaks")
    fd, path = tempfile.mkstemp(prefix="my-dte-wifi-", dir=runtime_dir)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(f"802-11-wireless-security.psk:{password}\n")
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        raise
    return path


@dataclass(frozen=True)
class Battery:
    percent: int
    charging: bool
    status: str


def battery_state(root: str = "/sys/class/power_supply") -> Battery | None:
    """Read Linux power_supply sysfs; aggregate packs, or return None without one."""
    packs: list[
        tuple[int, str, tuple[int, int] | None, tuple[int, int] | None]
    ] = []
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

        measurements: list[tuple[int, int] | None] = []
        for full_name, now_name in (("energy_full", "energy_now"), ("charge_full", "charge_now")):
            try:
                with open(os.path.join(path, full_name), encoding="ascii") as stream:
                    full = int(stream.read().strip())
                with open(os.path.join(path, now_name), encoding="ascii") as stream:
                    now = int(stream.read().strip())
                measurements.append((full, now) if full > 0 and now >= 0 else None)
            except (OSError, ValueError):
                measurements.append(None)
        energy, charge = measurements
        packs.append((percent, status, energy, charge))

    if not packs:
        return None
    if all(pack[2] is not None for pack in packs):
        full_total = sum(pack[2][0] for pack in packs if pack[2] is not None)
        now_total = sum(pack[2][1] for pack in packs if pack[2] is not None)
        percent = round(100 * now_total / full_total) if full_total else 0
    elif all(pack[3] is not None for pack in packs):
        full_total = sum(pack[3][0] for pack in packs if pack[3] is not None)
        now_total = sum(pack[3][1] for pack in packs if pack[3] is not None)
        percent = round(100 * now_total / full_total) if full_total else 0
    else:
        percent = round(sum(pack[0] for pack in packs) / len(packs))
    percent = max(0, min(100, percent))

    statuses = {status.lower() for _, status, _, _ in packs}
    if "discharging" in statuses:
        status = "Discharging"
    elif "charging" in statuses:
        status = "Charging"
    elif statuses == {"full"}:
        status = "Full"
    else:
        status = packs[0][1]
    return Battery(percent, status == "Charging", status)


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
