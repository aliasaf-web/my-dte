import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_dte import state


class BatteryTests(unittest.TestCase):
    def test_battery_state_reads_linux_sysfs(self):
        with tempfile.TemporaryDirectory() as root:
            battery = Path(root) / "BAT0"
            battery.mkdir()
            (battery / "type").write_text("Battery\n", encoding="ascii")
            (battery / "capacity").write_text("87\n", encoding="ascii")
            (battery / "status").write_text("Charging\n", encoding="ascii")
            self.assertEqual(
                state.battery_state(root),
                state.Battery(percent=87, charging=True, status="Charging"),
            )

    def test_battery_is_hidden_on_desktops(self):
        with tempfile.TemporaryDirectory() as root:
            power = Path(root) / "AC"
            power.mkdir()
            (power / "type").write_text("Mains\n", encoding="ascii")
            self.assertIsNone(state.battery_state(root))

    def test_multiple_batteries_are_energy_weighted(self):
        with tempfile.TemporaryDirectory() as root:
            for name, capacity, now, full, status in (
                ("BAT0", 80, 80, 100, "Discharging"),
                ("BAT1", 40, 120, 300, "Discharging"),
            ):
                battery = Path(root) / name
                battery.mkdir()
                (battery / "type").write_text("Battery\n", encoding="ascii")
                (battery / "capacity").write_text(f"{capacity}\n", encoding="ascii")
                (battery / "energy_now").write_text(f"{now}\n", encoding="ascii")
                (battery / "energy_full").write_text(f"{full}\n", encoding="ascii")
                (battery / "status").write_text(f"{status}\n", encoding="ascii")
            self.assertEqual(
                state.battery_state(root),
                state.Battery(percent=50, charging=False, status="Discharging"),
            )

    def test_battery_packs_with_different_measurement_units_fall_back_to_capacity(self):
        with tempfile.TemporaryDirectory() as root:
            for name, capacity, now_name, full_name, now, full in (
                ("BAT0", 80, "energy_now", "energy_full", 80, 100),
                ("BAT1", 40, "charge_now", "charge_full", 120, 300),
            ):
                battery = Path(root) / name
                battery.mkdir()
                (battery / "type").write_text("Battery\n", encoding="ascii")
                (battery / "capacity").write_text(f"{capacity}\n", encoding="ascii")
                (battery / now_name).write_text(f"{now}\n", encoding="ascii")
                (battery / full_name).write_text(f"{full}\n", encoding="ascii")
                (battery / "status").write_text("Discharging\n", encoding="ascii")
            result = state.battery_state(root)
            self.assertIsNotNone(result)
            self.assertEqual(result.percent, 60)

    def test_bad_or_missing_capacity_is_ignored(self):
        with tempfile.TemporaryDirectory() as root:
            battery = Path(root) / "BAT0"
            battery.mkdir()
            (battery / "type").write_text("Battery\n", encoding="ascii")
            (battery / "capacity").write_text("unknown\n", encoding="ascii")
            (battery / "status").write_text("Unknown\n", encoding="ascii")
            self.assertIsNone(state.battery_state(root))


class AdapterTests(unittest.TestCase):
    @patch("my_dte.state.command", side_effect=["enabled", "yes:Home\\:Office\\:5G\nno:Other:WPA2"])
    def test_wifi_state_handles_escaped_colons(self, mocked_command):
        self.assertEqual(state.wifi_state(), (True, "Home:Office:5G"))
        self.assertEqual(mocked_command.call_count, 2)

    @patch("my_dte.state.subprocess.run")
    @patch("my_dte.state.shutil.which", return_value="/usr/bin/nmcli")
    def test_command_forces_stable_locale(self, _which, mocked_run):
        mocked_run.return_value.stdout = "enabled"
        mocked_run.return_value.returncode = 0
        self.assertEqual(state.command("nmcli", "general"), "enabled")
        self.assertEqual(mocked_run.call_args.kwargs["env"]["LC_ALL"], "C")

    @patch("my_dte.state.shutil.which", return_value=None)
    def test_missing_system_command_is_safe(self, _which):
        self.assertEqual(state.command("nmcli", "general"), "")

    def test_nmcli_secret_file_is_private_and_uses_documented_key(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            path = state.create_nm_passwd_file("secret:with-colon", runtime_dir)
            try:
                self.assertEqual(stat.S_IMODE(Path(path).stat().st_mode), 0o600)
                self.assertEqual(
                    Path(path).read_text(encoding="utf-8"),
                    "802-11-wireless-security.psk:secret:with-colon\n",
                )
            finally:
                Path(path).unlink(missing_ok=True)

    def test_nmcli_secret_file_rejects_line_break_injection(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            with self.assertRaises(ValueError):
                state.create_nm_passwd_file("secret\n802-11-wireless-security.psk:other", runtime_dir)
            self.assertEqual(list(Path(runtime_dir).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
