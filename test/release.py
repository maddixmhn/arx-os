"""GitHub container smoke test. Never execute the downloaded application."""
import json
from pathlib import Path
import platform
import tempfile

import install

system = install.detect()
catalog = json.loads(Path("packages.json").read_text())
apps = ["arx-vpn"]
if system in ("debian", "ubuntu"):
    apps.append("arx-ai")
with tempfile.TemporaryDirectory() as directory:
    home = Path(directory)
    for app in apps:
        package = install.select(app, system, platform.machine(), catalog[app])
        install.manage(home, app, package, apply=True)
        launcher = home / ".local/bin" / app
        if not launcher.is_file():
            raise RuntimeError("Missing executable")
        install.manage(home, app, apply=True)
        if launcher.is_symlink() or (home / ".local/lib/arx-packages" / app).exists():
            raise RuntimeError("Incomplete removal")
