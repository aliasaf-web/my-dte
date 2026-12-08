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

    @patch("my_dte.state.shutil.which", return_value=None)
    def test_missing_system_command_is_safe(self, _which):
        self.assertEqual(state.command("nmcli", "general"), "")


if __name__ == "__main__":
    unittest.main()
