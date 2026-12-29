import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.release import prepare
from test.installer import machine


class ImageTests(unittest.TestCase):
    def test_pinned_deb(self):
        entry = json.loads(Path("packages.json").read_text())["arx-man"]
        hook = Path("config/hooks/normal/0510-arx-man.hook.chroot").read_text()
        self.assertEqual(entry["version"], "v0.1.0")
        for field in ("version=" + entry["version"], "file=arx-man.deb",
                      "sha256=" + entry["files"]["arx-man.deb"]):
            self.assertIn(field, hook.splitlines())
        self.assertLess(hook.index("sha256sum -c"), hook.index("apt-get install"))
        self.assertIn("polkit-mate-authentication-agent-1", hook)

    def test_disk_only_restart(self):
        live = machine("vm", "image.iso")
        disk = machine("vm")
        self.assertIn("-cdrom", live)
        self.assertNotIn("-cdrom", disk)
        self.assertNotIn("image.iso", disk)
        for arg in ("if=pflash,format=raw,file=vm/vars.fd",
                    "file=vm/disk.raw,format=raw,if=virtio"):
            self.assertIn(arg, live)
            self.assertIn(arg, disk)

    def test_release_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "arx.iso"
            for size in (4, 5, 8, 11):
                image.write_bytes(bytes(range(size)))
                out = Path(tmp) / str(size)
                prepare(image, out, 4)
                parts = sorted(out.glob("*.part*")) if size > 4 else [out / image.name]
                self.assertEqual(b"".join(p.read_bytes() for p in parts), image.read_bytes())
                self.assertTrue(all(0 < p.stat().st_size <= 4 for p in parts))
                def checksum(p):
                    return hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n"
                self.assertEqual((out / "SHA256SUMS").read_text(), "".join(map(checksum, parts)))
                self.assertEqual((out / "IMAGE.sha256").read_text(), checksum(image))

    def test_release_gate(self):
        workflow = Path(".github/workflows/build.yml").read_text()
        self.assertLess(workflow.index("bash test/boot.sh"), workflow.index("bash test/install.sh"))
        self.assertLess(workflow.index("bash test/install.sh"), workflow.index("name: arx-os-iso"))
        self.assertIn("needs: image", workflow)
        self.assertIn("docs/releases/$GITHUB_REF_NAME.md", workflow)
        self.assertTrue(Path("docs/releases/v0.2.0.md").is_file())
