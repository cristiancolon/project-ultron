#!/usr/bin/env python3
"""Fetch the exact public model revision and verify every file before use."""

import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen


ROOT = Path(__file__).parent
MANIFEST = json.loads((ROOT / "model-manifest.json").read_text())
DEST = ROOT / "model-cache"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    DEST.mkdir(exist_ok=True)
    for name, expected in MANIFEST["files"].items():
        path = DEST / name
        if path.exists() and sha256(path) == expected:
            print(f"verified {name}", flush=True)
            continue
        url = f"https://huggingface.co/{MANIFEST['repo']}/resolve/{MANIFEST['revision']}/{name}"
        temporary = DEST / (name + ".partial")
        try:
            with urlopen(url, timeout=180) as source, temporary.open("wb") as target:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    target.write(chunk)
            if sha256(temporary) != expected:
                raise ValueError(f"checksum mismatch for {name}")
            os.replace(temporary, path)
            print(f"verified {name}", flush=True)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
