"""Download and extract the Twiggy Genie v1 dataset into dataset/.

Source: https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip
"""

from __future__ import annotations

import sys
import urllib.request
import zipfile
from pathlib import Path

DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT_DIR / "dataset"
ZIP_PATH = DATASET_DIR / "twiggy_genie_v1.zip"


def find_existing_json_files(directory: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for name in ("restaurants.json", "dishes.json", "intents.json"):
        matches = list(directory.rglob(name))
        if matches:
            found[name] = matches[0]
    return found


def main() -> int:
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    if not ZIP_PATH.exists():
        print(f"Downloading dataset from {DATASET_URL} ...")
        try:
            urllib.request.urlretrieve(DATASET_URL, ZIP_PATH)
        except Exception as exc:
            print(f"ERROR: Failed to download dataset: {exc}", file=sys.stderr)
            return 1
        print(f"Saved {ZIP_PATH} ({ZIP_PATH.stat().st_size:,} bytes)")
    else:
        print(f"Using existing archive: {ZIP_PATH} ({ZIP_PATH.stat().st_size:,} bytes)")

    existing = find_existing_json_files(DATASET_DIR)
    if len(existing) < 3:
        print(f"Extracting {ZIP_PATH} into {DATASET_DIR} ...")
        with zipfile.ZipFile(ZIP_PATH, "r") as zf:
            zf.extractall(DATASET_DIR)
        existing = find_existing_json_files(DATASET_DIR)

    missing = {"restaurants.json", "dishes.json", "intents.json"} - set(existing.keys())
    if missing:
        print(f"ERROR: Missing expected files after extraction: {sorted(missing)}", file=sys.stderr)
        return 1

    print("Dataset files ready:")
    for name, path in sorted(existing.items()):
        print(f"  - {name}: {path.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
