import sys
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class SessionMetadataTests(unittest.TestCase):
    def test_labwc_configuration_is_well_formed_and_has_four_workspaces(self):
        root = ET.parse(ROOT / "tools/share/labwc/rc.xml").getroot()
        self.assertEqual(root.tag, "labwc_config")
        self.assertEqual(root.find("desktops").attrib["number"], "4")
        actions = [node.attrib.get("name") for node in root.findall(".//action")]
        self.assertIn("GoToDesktop", actions)
        self.assertIn("Execute", actions)

    def test_wayland_session_points_to_installed_session_runner(self):
        contents = (ROOT / "tools/share/wayland-sessions/my-dte.desktop").read_text()
        self.assertIn("Exec=/usr/bin/my-dte-session", contents)
        self.assertIn("DesktopNames=MyDTE;", contents)

    def test_greeter_authenticates_then_starts_the_session_directly(self):
        greeter = (ROOT / "tools/my-dte-greeter").read_text()
        installer = (ROOT / "tools/install-debian.sh").read_text()
        config = (ROOT / "tools/share/greetd/config.toml").read_text()
        self.assertIn("/usr/sbin/agreety --cmd /usr/bin/my-dte-session", greeter)
        self.assertNotIn("cage", installer)
        self.assertNotIn("gtkgreet", installer)
        self.assertIn('command = "/usr/bin/my-dte-greeter"', config)
        self.assertIn('user = "_greetd"', config)
        self.assertIn("command[[:space:]]*=.*agreety", installer)

    def test_existing_labwc_autostart_receives_panel_command_when_missing(self):
        setup = (ROOT / "tools/my-dte-user-setup").read_text()
        self.assertIn("if ! grep -Fq 'my-dte-shell'", setup)
        self.assertIn("cat >>", setup)
        self.assertIn("my-dte-shell >>", setup)

    def test_user_session_clears_greeter_config_directory(self):
        contents = (ROOT / "tools/my-dte-session").read_text()
        self.assertIn('"${XDG_CONFIG_HOME:-}" = /etc/greetd/xdg', contents)
        self.assertIn("unset XDG_CONFIG_HOME", contents)
        self.assertIn("unset WAYLAND_DISPLAY WAYLAND_SOCKET DISPLAY", contents)
        self.assertIn('session.log', contents)
        self.assertLess(contents.index("unset XDG_CONFIG_HOME"), contents.index("my-dte-user-setup"))

    def test_installer_is_debian_13_specific_and_does_not_use_remote_scripts(self):
        contents = (ROOT / "tools/install-debian.sh").read_text()
        self.assertIn('"${VERSION_ID:-}" != 13', contents)
        self.assertNotIn("curl |", contents)
        self.assertNotIn("wget |", contents)
        self.assertIn("apt-get install -y systemd systemd-sysv", contents)

    def test_external_interfaces_are_cross_referenced(self):
        sources = (ROOT / "docs/SOURCES.md").read_text()
        for topic in ("GTK4 Layer Shell", "labwc", "greetd", "NetworkManager", "WirePlumber"):
            self.assertIn(topic, sources)
        self.assertIn("first-party", sources)


if __name__ == "__main__":
    unittest.main()
