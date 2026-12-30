"""Refresh public release assets. Never replace a reviewed digest in place."""
import json
import re
import subprocess
from pathlib import Path

manifest = Path(__file__).resolve().parents[1] / "packages.json"


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", "--paginate", "--slurp", path]))


def refresh(entry):
    repo = entry["repository"]
    pages = api(f"repos/{repo}/releases?per_page=100")
    release = next((r for page in pages for r in page
                    if not r["draft"] and not r["prerelease"]), None)
    if not release:
        if entry["version"]:
            raise ValueError(f"{repo}: release disappeared")
        return
    version = release["tag_name"]
    files = {}
    for page in api(f"repos/{repo}/releases/{release['id']}/assets?per_page=100"):
        for asset in page:
            name = asset["name"]
            if not name.endswith((".deb", ".rpm", ".tar.gz", ".pkg.tar.zst")):
                continue
            digest = asset.get("digest") or ""
            if not re.fullmatch("sha256:[a-f0-9]{64}", digest):
                raise ValueError(f"{repo}: missing SHA-256 for {name}")
            files[name] = digest[7:]
    if version == entry["version"] and not entry["files"].items() <= files.items():
        raise ValueError(f"{repo}: asset changed or disappeared")
    entry.update(version=version, files=dict(sorted(files.items())))


if __name__ == "__main__":
    entries = json.loads(manifest.read_text())
    for name in ("arxcode", "arx-man", "arx-ai", "arx-arena", "arx-vpn", "arx-plugins"):
        refresh(entries[name])
    manifest.write_text(json.dumps(entries, indent=2) + "\n")
