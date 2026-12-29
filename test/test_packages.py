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
        self.package = ("MSX-test.tar.gz", "https://example.invalid", hashlib.sha256(self.data).hexdigest())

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
                name, url, digest = install.select("msx", system, arch, self.catalog["msx"])
                self.assertTrue(name.endswith(arch + ".tar.gz"))
                self.assertTrue(url.endswith("/" + name))
                self.assertRegex(digest, "^[a-f0-9]{64}$")
            if system in ("ubuntu", "debian"):
                self.assertTrue(install.select("arx-ai", system, "x86_64", self.catalog["arx-ai"])[0].endswith(".deb"))
            else:
                with self.assertRaises(ValueError):
                    install.select("arx-ai", system, "x86_64", self.catalog["arx-ai"])

    def test_lifecycle(self):
        link = self.home / ".local/bin/msx"
        with patch("install.urlopen") as fetch:
            install.manage(self.home, "msx", self.package)
            fetch.assert_not_called()
            self.assertFalse(link.parent.exists())
            fetch.return_value = io.BytesIO(b"wrong")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                install.manage(self.home, "msx", self.package, True)
            self.assertFalse(link.exists())
            fetch.return_value = io.BytesIO(self.data)
            install.manage(self.home, "msx", self.package, True)
            self.assertEqual(link.read_bytes(), b"ok")
            with self.assertRaises(ValueError):
                install.manage(self.home, "msx", self.package, True)
        install.manage(self.home, "msx")
        target = link.readlink()
        link.unlink()
        link.write_text("mine")
        with self.assertRaises(ValueError):
            install.manage(self.home, "msx", apply=True)
        self.assertEqual(link.read_text(), "mine")
        link.unlink()
        link.symlink_to(target)
        install.manage(self.home, "msx", apply=True)
        self.assertFalse(link.is_symlink())
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            install.manage(self.home, "msx", apply=True)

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
