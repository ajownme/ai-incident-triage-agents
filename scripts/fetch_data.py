"""Fetch a pinned incident-dataset release from the pipeline repo and verify it.

    python scripts/fetch_data.py 1.1        # -> data/v1.1 (replaces it), checked against MANIFEST.json
    python scripts/fetch_data.py --verify 1.1 # only re-check the vendored copy

The dataset is produced by github.com/ajownme/mq-to-kafka-migration-lab (data contract:
docs/DATA-CONTRACT.md there). It is vendored in this repo so tests and CI never need the network.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = "ajownme/mq-to-kafka-migration-lab"
SUPPORTED_CONTRACT = 1
ROOT = Path(__file__).resolve().parents[1]


def verify(d: Path) -> None:
    m = json.loads((d / "MANIFEST.json").read_text())
    if m["contract_version"] != SUPPORTED_CONTRACT:
        raise SystemExit(f"contract v{m['contract_version']} not supported (want v{SUPPORTED_CONTRACT})")
    bad = [f for f, h in m["files"].items() if hashlib.sha256((d / f).read_bytes()).hexdigest() != h]
    if bad:
        raise SystemExit(f"checksum mismatch: {bad}")
    print(f"{d}: contract v{m['contract_version']}, {len(m['files'])} files OK, "
          f"source commit {m['source_commit'][:7]}")


def main(args: list[str]) -> None:
    version = args[-1] if args and args[-1] != "--verify" else "1.1"
    dest = ROOT / "data" / f"v{version}"
    if "--verify" not in args:
        url = f"https://github.com/{REPO}/releases/download/data-v{version}/incident-dataset-v{version}.zip"
        with urllib.request.urlopen(url) as r:
            blob = r.read()
        shutil.rmtree(dest, ignore_errors=True)
        zipfile.ZipFile(io.BytesIO(blob)).extractall(dest)
    verify(dest)


if __name__ == "__main__":
    main(sys.argv[1:])
