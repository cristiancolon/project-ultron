#!/usr/bin/env python3
"""Check pinned public model configurations without downloading weight files."""

import json
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

import transformers
from transformers import AutoConfig


ROOT = Path(__file__).parent
CATALOG = json.loads((ROOT / "full-model-candidates.json").read_text())
CACHE = ROOT / "model-cache"


def main() -> None:
    CACHE.mkdir(exist_ok=True)
    results = []
    for candidate in CATALOG["models"]:
        url = f"https://huggingface.co/{candidate['id']}/resolve/{candidate['revision']}/config.json"
        with tempfile.TemporaryDirectory(dir=CACHE) as directory:
            config_path = Path(directory) / "config.json"
            with urlopen(url, timeout=30) as response:
                config_path.write_bytes(response.read())
            declared_type = json.loads(config_path.read_text())["model_type"]
            try:
                parsed = AutoConfig.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
                recognized_type = parsed.model_type
                status = "ok" if declared_type == recognized_type == candidate["model_type"] else "mismatch"
                error = None
            except (ValueError, OSError, KeyError) as exc:
                status = "unsupported"
                recognized_type = None
                error = str(exc).splitlines()[0]
            results.append({
                "model": candidate["id"],
                "revision": candidate["revision"],
                "declared_type": declared_type,
                "recognized_type": recognized_type,
                "status": status,
                "error": error,
            })
    print(json.dumps({"transformers": transformers.__version__, "models": results}, indent=2))
    if any(item["status"] != "ok" for item in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
