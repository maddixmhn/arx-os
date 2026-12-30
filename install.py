#!/usr/bin/env python3
"""Install reviewed Linux builds for the current user."""
import argparse
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

SYSTEMS = {"debian", "ubuntu", "fedora", "arch", "opensuse", "opensuse-leap", "opensuse-tumbleweed"}
APPS = ("arxcode", "arx-vpn", "arx-ai")


def detect(path=Path("/etc/os-release")):
    for line in path.read_text().splitlines():
        if line.startswith("ID="):
            system = line[3:].strip().strip("\"'")
            if system in SYSTEMS:
                return system
    raise ValueError("Unsupported Linux distribution")


def select(app, system, arch, entry):
    if arch not in ("x86_64", "aarch64"):
        raise ValueError("Unsupported architecture")
    if app == "arx-vpn":
        suffix = f"-linux-{arch}.tar.gz"
    elif app == "arx-ai" and system in ("debian", "ubuntu") and arch == "x86_64":
        suffix = "-amd64.deb"
    elif app == "arxcode" and arch == "x86_64":
        suffix = "arxcode-linux-x64-baseline.tar.gz"
    else:
        raise ValueError("Not yet available on this system")
    matches = [f for f in entry["files"] if f.endswith(suffix)]
    if len(matches) != 1 or not re.fullmatch(r"[\w.+-]+", matches[0], re.ASCII):
        raise ValueError("No unique release file available yet")
    name = matches[0]
    if entry["repository"] != "maddixmhn/" + app:
        raise ValueError("Unexpected repository")
    tag = quote(entry["version"], safe="")
    return name, f"https://github.com/maddixmhn/{app}/releases/download/{tag}/{name}", entry["files"][name]


def unpack(source, digest, dest):
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("SHA-256 mismatch")
    if source.suffix == ".deb":
        subprocess.run(["dpkg-deb", "-x", source, dest], check=True)
        desktop, = dest.glob("usr/share/applications/*.desktop")
        # Only accept a direct executable under /opt, never run a desktop command.
        line = next(s[5:] for s in desktop.read_text().splitlines() if s.startswith("Exec="))
        binary = shlex.split(line)[0]
        if not binary.startswith("/opt/"):
            raise ValueError("Unexpected desktop launcher")
        target = dest / binary[1:]
    else:
        with tarfile.open(source, "r:gz") as archive:
            archive.extractall(dest, filter="data")
        if source.name.startswith("ARX-VPN-"):
            target, = [f for f in dest.glob("*/bin/*") if f.is_file() and os.access(f, os.X_OK)]
        else:
            target = dest / "arxcode"
    if not target.resolve().is_relative_to(dest.resolve()) or not target.is_file() or not os.access(target, os.X_OK):
        raise ValueError("Missing or unsafe executable")
    return target.relative_to(dest)


def manage(home, app, package=None, apply=False):
    base = home / ".local/lib/arx-packages"
    folder = base / app
    link = home / ".local/bin" / app
    marker = folder / ".arx-installed"
    if package is None:
        print("Remove", folder, "and", link)
        if folder.is_symlink() or not marker.is_file() or marker.is_symlink():
            raise ValueError("No managed installation")
        target = Path(marker.read_text())
        if target.is_absolute() or ".." in target.parts:
            raise ValueError("Invalid installation record")
        if link.is_symlink() and link.readlink() == folder / target:
            if apply:
                link.unlink()
        elif os.path.lexists(link):
            raise ValueError("Launcher changed, refusing removal")
        if apply:
            shutil.rmtree(folder)
            try:
                base.rmdir()
            except OSError:
                pass  # Other applications may remain.
        return
    name, url, digest = package
    print(f"Download {url}\nCheck SHA-256 {digest}\nInstall in {folder}\nLink {link}")
    if os.path.lexists(link) or os.path.lexists(folder):
        raise ValueError("Destination exists. Remove the previous installation first.")
    if not apply:
        return
    base.mkdir(parents=True, exist_ok=True)
    link.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        source = Path(tmp) / name
        with urlopen(url, timeout=60) as response, source.open("xb") as out:
            shutil.copyfileobj(response, out)
        stage = Path(tmp) / "app"
        stage.mkdir()
        target = unpack(source, digest, stage)
        with (stage / marker.name).open("x") as record:
            record.write(str(target))
        stage.rename(folder)
        try:
            link.symlink_to(folder / target)
        except OSError:
            shutil.rmtree(folder)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "remove"])
    parser.add_argument("app", choices=APPS)
    parser.add_argument("--apply", action="store_true", help="execute the plan")
    args = parser.parse_args()
    try:
        if os.geteuid() == 0:
            raise ValueError("Run as a regular user")
        package = None
        if args.action == "install":
            system = detect()
            arch = platform.machine()
            print(system, arch)
            catalog = json.loads(Path(__file__).with_name("packages.json").read_text())
            package = select(args.app, system, arch, catalog[args.app])
        manage(Path.home(), args.app, package, args.apply)
        if not args.apply:
            print("Preview only. Add --apply to proceed.")
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError, StopIteration) as error:
        parser.error(str(error) or "Invalid package")
