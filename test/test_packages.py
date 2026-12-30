import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import tarfile
import unittest
from unittest.mock import patch

import install
from scripts import refresh


class Packages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.catalog = json.loads(refresh.manifest.read_text())
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            item = tarfile.TarInfo("MSX/bin/MSX")
            item.mode = 0o755
            item.size = 2
            archive.addfile(item, io.BytesIO(b"ok"))
        self.data = stream.getvalue()
        self.package = ("ARX-VPN-test.tar.gz", "https://example.invalid", hashlib.sha256(self.data).hexdigest())

    def test_detect(self):
        path = self.home / "os-release"
        for name in ("debian", "ubuntu", "fedora", "arch", "opensuse-leap", "opensuse-tumbleweed"):
            path.write_text(f'ID_LIKE=other\nID="{name}"\n')
            self.assertEqual(install.detect(path), name)
        path.write_text("ID_LIKE=debian\nID=other")
        with self.assertRaises(ValueError):
            install.detect(path)
        if "EXPECTED_ID" in os.environ:
            self.assertEqual(install.detect(), os.environ["EXPECTED_ID"])

    def test_matrix(self):
        for system in install.SYSTEMS:
            for arch in ("aarch64", "x86_64"):
                name, url, digest = install.select("arx-vpn", system, arch, self.catalog["arx-vpn"])
                self.assertTrue(name.endswith(arch + ".tar.gz"))
                self.assertTrue(url.endswith("/" + name))
                self.assertRegex(digest, "^[a-f0-9]{64}$")
            if system in ("ubuntu", "debian"):
                self.assertTrue(install.select("arx-ai", system, "x86_64", self.catalog["arx-ai"])[0].endswith(".deb"))
            else:
                with self.assertRaises(ValueError):
                    install.select("arx-ai", system, "x86_64", self.catalog["arx-ai"])

    def test_lifecycle(self):
        link = self.home / ".local/bin/arx-vpn"
        with patch("install.urlopen") as fetch:
            install.manage(self.home, "arx-vpn", self.package)
            fetch.assert_not_called()
            self.assertFalse(link.parent.exists())
            fetch.return_value = io.BytesIO(b"wrong")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                install.manage(self.home, "arx-vpn", self.package, True)
            self.assertFalse(link.exists())
            fetch.return_value = io.BytesIO(self.data)
            install.manage(self.home, "arx-vpn", self.package, True)
            self.assertEqual(link.read_bytes(), b"ok")
            with self.assertRaises(ValueError):
                install.manage(self.home, "arx-vpn", self.package, True)
        install.manage(self.home, "arx-vpn")
        target = link.readlink()
        link.unlink()
        link.write_text("mine")
        with self.assertRaises(ValueError):
            install.manage(self.home, "arx-vpn", apply=True)
        self.assertEqual(link.read_text(), "mine")
        link.unlink()
        link.symlink_to(target)
        install.manage(self.home, "arx-vpn", apply=True)
        self.assertFalse(link.is_symlink())
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            install.manage(self.home, "arx-vpn", apply=True)

    def test_refresh(self):
        entry = dict(repository="org/project", version=None, files={})
        releases = [[dict(draft=True)], [dict(draft=False, prerelease=False, tag_name="v1", id=2)]]
        asset = dict(name="app.deb", digest="sha256:" + "a"*64)
        with patch.object(refresh, "api", side_effect=[releases, [[asset]]]):
            refresh.refresh(entry)
        self.assertEqual(entry["files"], {"app.deb": "a"*64})
        for digest in (None, "sha256:" + "b"*64):
            asset["digest"] = digest
            with patch.object(refresh, "api", side_effect=[releases, [[asset]]]), self.assertRaises(ValueError):
                refresh.refresh(entry)

    def test_debian_launcher(self):
        def extract(command, check):
            self.assertEqual(command[:2], ["dpkg-deb", "-x"])
            dest = command[-1]
            desktop = dest / "usr/share/applications/app.desktop"
            desktop.parent.mkdir(parents=True)
            desktop.write_text('Exec="/opt/ARX AI/arx-ai" %U')
            binary = dest / "opt/ARX AI/arx-ai"
            binary.parent.mkdir(parents=True)
            binary.write_text("demo")
            binary.chmod(0o755)
        with patch("install.urlopen", return_value=io.BytesIO(self.data)), patch("install.subprocess.run", side_effect=extract):
            install.manage(self.home, "arx-ai", ("test.deb", self.package[1], self.package[2]), True)
        self.assertEqual((self.home / ".local/bin/arx-ai").read_text(), "demo")

    def test_kernel_rejects_wrong_signer_and_bad_signature(self):
        import subprocess
        script = Path("scripts/kernel.sh").resolve()
        for name, body in {
            "curl": "exit 0", "xz": "exit 0",
            "gpg": 'case "$*" in *--verify*) touch "$VERIFIED"; echo "[GNUPG:] VALIDSIG wrong"; exit "$VERIFY";; esac',
            "tar": 'touch "$SENTINEL"; exit 1',
        }.items():
            tool = self.home / name
            tool.write_text("#!/bin/sh\n" + body + "\n")
            tool.chmod(0o755)
        sentinel = self.home / "extracted"
        for code in ("0", "1"):
            verified = self.home / ("verified-" + code)
            env = dict(os.environ, TMPDIR=str(self.home), VERIFIED=str(verified), PATH=f"{self.home}:{os.environ['PATH']}", VERIFY=code, SENTINEL=str(sentinel))
            result = subprocess.run(["bash", script], cwd=self.home, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(verified.exists())
            self.assertFalse(sentinel.exists())

    def test_image_gets_the_kernel_that_was_built(self):
        import re
        import subprocess
        tool = self.home / "lb"
        tool.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        tool.chmod(0o755)
        version = re.search(r"^tag=v([\d.]+)", Path("scripts/kernel.sh").read_text(), re.M)[1]
        env = dict(os.environ, PATH=f"{self.home}:{os.environ['PATH']}")
        words = subprocess.run(["sh", "auto/config"], env=env, capture_output=True, text=True, check=True).stdout.split("\n")
        self.assertEqual(words[words.index("--linux-packages") + 1], "linux-image-" + version)

    def test_every_program_the_menus_start_is_in_the_image(self):
        import re
        tree = Path("config/includes.chroot")
        installed = {"arx-man"}  # by config/hooks/normal/0510-arx-man.hook.chroot
        for entry in tree.rglob("*.desktop"):
            line = re.search(r"^Exec=(.*)$", entry.read_text(), re.M)[1]
            for name in set(re.findall(r"(?<![\w/-])arx-[a-z]+", line)) - installed:
                program = tree / "usr/local/bin" / name
                self.assertTrue(os.access(program, os.X_OK), f"{entry.name} starts {name}")


class Desktop(unittest.TestCase):
    tree = Path("config/includes.chroot")
    profile = tree / "etc/skel/.config"
    hook = Path("config/hooks/normal/0600-look.hook.chroot").read_text()
    packages = set(Path("config/package-lists/arx.list.chroot").read_text().split())

    def channel(self, name):
        import xml.etree.ElementTree as ET
        root = ET.parse(self.profile / f"xfce4/xfconf/xfce-perchannel-xml/{name}.xml").getroot()
        self.assertEqual(root.get("name"), name)
        return root

    def test_one_panel_and_providers(self):
        panel = self.channel("xfce4-panel")
        panels = panel.find("./property[@name='panels']")
        self.assertEqual([v.get("value") for v in panels.findall("value")], ["1"])
        ids = panels.findall("./property[@name='panel-1']/property[@name='plugin-ids']/value")
        plugins = panel.find("./property[@name='plugins']")
        ordered = [plugins.find("property[@name='plugin-%s']" % v.get("value")) for v in ids]
        self.assertEqual([p.get("value") for p in ordered],
                         ["applicationsmenu"] + ["launcher"] * 6 + [
                             "tasklist", "separator", "systray", "pulseaudio",
                             "power-manager-plugin", "xkb", "clock"])
        self.assertEqual(ordered[0].find("property[@name='button-title']").get("value"), "ARX")
        self.assertEqual(ordered[0].find("property[@name='button-icon']").get("value"),
                         "/usr/share/arx/rook.svg")
        self.assertTrue({"xfce4-panel", "xfce4-xkb-plugin", "xfce4-power-manager-plugins",
                         "xfce4-pulseaudio-plugin", "network-manager-applet", "pipewire-audio",
                         "thunar", "chromium", "xfce4-terminal", "xkb-data", "xfce4-settings",
                         "xfdesktop4"} <= self.packages)
        for i, app in enumerate(["arx-man", "arx", "arxcode", "xfce4-terminal", "thunar", "chromium"], 2):
            self.assertEqual(ordered[i-1].get("name"), f"plugin-{i}")
            self.assertEqual(ordered[i-1].find("property[@name='items']/value").get("value"), "app.desktop")
            self.assertIn(f"{i}:{app}", self.hook.replace(";", " ").split())
        keyboard = self.channel("keyboard-layout")
        self.assertEqual(keyboard.find(".//property[@name='XkbLayout']").get("value"), "us,ir")
        self.assertEqual(keyboard.find(".//property[@name='XkbDisable']").get("value"), "false")
        self.assertEqual(self.channel("xfce4-desktop").find(".//property[@name='show']").get("value"), "false")
        # Debian's script asks xdg-user-dir for the desktop folder and marks the installer as trusted through gvfs.
        self.assertTrue({"gvfs", "xdg-user-dirs"} <= self.packages)

    def test_every_launcher_looks_different(self):
        icons = [line for path in (self.tree / "usr/share/applications").glob("*.desktop")
                 for line in path.read_text().splitlines() if line.startswith("Icon=")]
        self.assertEqual(len(icons), len(set(icons)))
        self.assertNotIn("Icon=/usr/share/arx/rook.svg", icons)  # the rook is the menu

    def test_launch_commands_and_icons(self):
        import configparser
        import shlex
        import xml.etree.ElementTree as ET
        hooks = Path("config/hooks/normal")
        man = (hooks / "0510-arx-man.hook.chroot").read_text()
        self.assertIn("/usr/bin/arx-man", man)
        self.assertIn("/usr/share/icons/hicolor/scalable/apps/arx-man.svg", man)
        self.assertIn("/usr/local/bin/arxcode", (hooks / "0500-arx.hook.chroot").read_text())
        self.assertTrue({"mate-polkit", "librsvg2-common", "chromium"} <= self.packages)
        for path in self.tree.rglob("*.desktop"):
            config = configparser.ConfigParser(interpolation=None)
            config.read(path)
            entry = config["Desktop Entry"]
            command = shlex.split(entry["Exec"])
            if command[0] == "env":
                self.assertEqual(command, ["env", "BROWSER=arx-window", "arx-man"])
                command = ["arx-window"]
            if command[0] != "/usr/libexec/polkit-mate-authentication-agent-1" and command[0] != "arxcode":
                self.assertTrue(os.access(self.tree / "usr/local/bin" / command[0], os.X_OK), path)
            if "Icon" in entry and entry["Icon"] != "arx-man":
                ET.parse(self.tree / entry["Icon"].lstrip("/"))
            if path.name == "arx-man.desktop":
                self.assertEqual(entry["Icon"], "arx-man")
                if path.parent.name == "applications":
                    self.assertEqual(entry["StartupWMClass"], "arx-man")
        window = (self.tree / "usr/local/bin/arx-window").read_text()
        self.assertIn("chromium --app=", window)
        self.assertIn("--class=arx-man ", window)
        self.assertIn("--user-data-dir=", window)
        for icon in ("rook", "man", "agent", "install", "terminal", "files", "browser"):
            ET.parse(self.tree / f"usr/share/arx/{icon}.svg")

    def test_dark_defaults(self):
        self.assertTrue({"greybird-gtk-theme", "adwaita-icon-theme", "xfwm4", "xfce4-notifyd",
                         "lightdm", "lightdm-gtk-greeter"} <= self.packages)
        for channel, name, value in [
            ("xsettings", "ThemeName", "Greybird-dark"), ("xsettings", "IconThemeName", "Adwaita"),
            ("xfwm4", "theme", "Greybird-dark"), ("xfce4-notifyd", "theme", "ARX"),
            ("xfce4-terminal", "color-background", "#080808"),
            ("xfce4-terminal", "color-foreground", "#fafafa"),
        ]:
            self.assertEqual(self.channel(channel).find(f".//property[@name='{name}']").get("value"), value)
        self.assertIn("#XfceNotifyWindow", (self.tree / "usr/share/themes/ARX/xfce-notify-4.0/gtk.css").read_text())
        self.assertIn(".xfce4-panel", (self.profile / "gtk-3.0/gtk.css").read_text())
        login = (self.tree / "etc/lightdm/lightdm-gtk-greeter.conf.d/90-arx.conf").read_text()
        for setting in ["theme-name=Greybird-dark", "icon-theme-name=Adwaita",
                        "background=/usr/share/arx/desktop.png", "default-user-image=/usr/share/arx/rook.svg"]:
            self.assertIn(setting, login.splitlines())

    def test_live_and_installer(self):
        self.assertIn("user-fullname=ARX ", Path("auto/config").read_text())
        self.assertTrue({"live-config", "calamares", "calamares-settings-debian"} <= self.packages)
        self.assertIn("branding: arx", self.hook)
        brand = self.tree / "etc/calamares/branding/arx"
        desc = (brand / "branding.desc").read_text()
        for field in ["componentName: arx", "productName: ARX OS", "Debian 13", "slideshow: show.qml",
                      "productIcon: rook.svg", "productWelcome: desktop.png"]:
            self.assertIn(field, desc)
        self.assertIn("desktop.png", (brand / "show.qml").read_text())
        self.assertTrue((self.tree / "usr/share/arx/desktop.png").is_file())

    def test_build_panel_launchers(self):
        import shutil
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            apps = root / "usr/share/applications"
            shutil.copytree(self.tree / "usr/share/applications", apps)
            for name in ("xfce4-terminal", "thunar", "chromium"):
                (apps / f"{name}.desktop").write_text(f"[Desktop Entry]\nExec={name}\nIcon={name}\n")
            fragment = self.hook[self.hook.index("panel=/"):self.hook.index("test -x /usr/bin/nm-applet")]
            fragment = fragment.replace("panel=/etc", 'panel="$1"/etc').replace('source="/usr', 'source="$1/usr')
            subprocess.run(["sh", "-ec", fragment, "panel", tmp], check=True)
            panel = root / "etc/skel/.config/xfce4/panel"
            for i, (command, icon) in enumerate([
                ("env BROWSER=arx-window arx-man", "/usr/share/arx/man.svg"), ("arx-web", "/usr/share/arx/agent.svg"),
                ("arxcode", "/usr/share/arx/code.svg"), ("xfce4-terminal", "/usr/share/arx/terminal.svg"),
                ("thunar", "/usr/share/arx/files.svg"), ("chromium", "/usr/share/arx/browser.svg"),
            ], 2):
                lines = (panel / f"launcher-{i}/app.desktop").read_text().splitlines()
                self.assertIn("Exec=" + command, lines)
                self.assertIn("Icon=" + icon, lines)
