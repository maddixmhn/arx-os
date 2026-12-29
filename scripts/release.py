"""Prepare the tested ISO for GitHub Releases."""
import hashlib
from pathlib import Path
import sys


def prepare(image, out, limit=1_900_000_000):
    out.mkdir()
    whole = hashlib.sha256()
    sums = []
    size = image.stat().st_size
    with image.open("rb") as source:
        while source.tell() < size:
            name = image.name + (f".part{len(sums):03d}" if size > limit else "")
            digest = hashlib.sha256()
            with (out / name).open("wb") as target:
                remaining = min(limit, size - source.tell())
                while remaining:
                    data = source.read(min(1024 * 1024, remaining))
                    if not data:
                        raise ValueError("Truncated image")
                    target.write(data)
                    digest.update(data)
                    whole.update(data)
                    remaining -= len(data)
            sums.append(f"{digest.hexdigest()}  {name}\n")
    if not sums:
        raise ValueError("Empty image")
    (out / "SHA256SUMS").write_text("".join(sums))
    (out / "IMAGE.sha256").write_text(f"{whole.hexdigest()}  {image.name}\n")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path("release"))
