from __future__ import annotations

"""Utility to download dataset files listed in configs/data_sources.yaml.

Maintains a small JSON of observed checksums so we can record downloads that didn;t include an expected checksum.
basically just try to download each candidate URL and verify checksum when provided so dataset acquisition reproducible and record computed checksums
when upstream metadata isn't done
"""

from pathlib import Path
import argparse
import hashlib
import json
import time
from typing import Dict, List, Tuple

import requests
import yaml


# Files and network timeout configuration
CONFIG_PATH = Path("configs/data_sources.yaml")
CHECKSUMS_PATH = Path("configs/checksums.json")
# requests timeout: (connect, read)
DEFAULT_TIMEOUT = (15, 120)


def compute_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    #Return the SHA-256 hex digest for a file so it reads in chunks and keeps memory usage low
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def load_config() -> Dict:
    #Load and return the data sources yaml as python dict
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def load_checksums() -> Dict:
    #load  local checksums json and returns empty dict if missing.
    if CHECKSUMS_PATH.exists():
        return json.loads(CHECKSUMS_PATH.read_text(encoding="utf-8"))
    return {}


def save_checksums(obj: Dict) -> None:
    #make sure the parent directory exists before writing lol
  
    CHECKSUMS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHECKSUMS_PATH.write_text(json.dumps(obj, indent=2), encoding="utf-8")


def download_file(url: str, destination: Path, timeout: Tuple[int, int] = DEFAULT_TIMEOUT) -> None:
    #download a URL to the destination using a .part temp file

    #the rename avoids leaving partial files if the download fails or is interrupted (like my pc dying on me)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        tmp = destination.with_suffix(destination.suffix + ".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(1024 * 256):
                if chunk:
                    fh.write(chunk)
        tmp.rename(destination)


def attempt_download(url: str, destination: Path, expected_sha256: str | None) -> Tuple[bool, str | None]:
    #try to download / optionally verify checksums

    #returns (success, actual_sha256_or_none).
    #if there's a checksum mismatch the file is removed to allow retries
    try:
        download_file(url, destination)
        actual = compute_sha256(destination)
        if expected_sha256 and expected_sha256 != actual:
            # upstream gives a checksum that doesn't match the bytes we downloaded
            # Remove  file so runs after can retry.
            print(f"[ERROR] checksum mismatch for {destination.name}")
            destination.unlink(missing_ok=True)
            return False, None
        return True, actual
    except Exception as exc:  # network or IO errors
        print(f"[WARN] download failed for {url}: {exc}")
        return False, None


def plan_cicids_targets(base_dir: Path, mirrors: List[Dict]) -> List[tuple]:
    #download plan for CICIDS2017 dataset based on known filenames.
    mapping = {
        "monday.csv": "monday.csv",
        "tuesday.csv": "tuesday.csv",
        "wednesday.csv": "wednesday.csv",
        "thursday.csv": "thursday.csv",
        "friday.csv": "friday.csv",
        "generatedlabelledflows.zip": "GeneratedLabelledFlows.zip",
        "machinelearningcsv.zip": "MachineLearningCSV.zip",
    }
    plan: List[tuple] = []
    for entry in mirrors:
        url = entry["url"]
        for key, filename in mapping.items():
            if url.lower().endswith(key.lower()):
                plan.append((url, base_dir / filename, entry.get("sha256")))
    return plan


def plan_nsl_targets(base_dir: Path, mirrors: List[Dict]) -> List[tuple]:
    # download plan for NSL-KDD by matching url encoded names

   # convert the url name to a readable filename on.
    mapping = {"KDDTrain%2B.txt": "KDDTrain+.txt", "KDDTest%2B.txt": "KDDTest+.txt"}
    plan: List[tuple] = []
    for entry in mirrors:
        url = entry["url"]
        for key, filename in mapping.items():
            if key in url:
                plan.append((url, base_dir / filename, entry.get("sha256")))
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Download dataset artifacts listed in configs/data_sources.yaml")
    ap.add_argument("dataset", choices=["cicids2017", "nsl_kdd"])
    ap.add_argument("--prefer", choices=["hf", "fallback", "zenodo"], default=None,
                    help="Prefer fallback mirrors when set to 'fallback'")
    ap.add_argument("--to", default="data/raw", help="Base output directory")
    args = ap.parse_args()

    # load dataset mirror config and local checksum database
    cfg = load_config()[args.dataset]
    checks = load_checksums()
    out_base = Path(args.to)

    # set an ordered list of mirrors based on --prefer
    primary = cfg["mirrors"]
    fallbacks = cfg.get("fallbacks", [])
    ordered = (fallbacks + primary) if args.prefer == "fallback" else (primary + fallbacks)

    if args.dataset == "cicids2017":
        plan = plan_cicids_targets(out_base / "cicids2017", ordered)
    else:  # nsl_kdd
        plan = plan_nsl_targets(out_base / "nsl_kdd", ordered)

    changed = False
    for url, destination, expected in plan:
        label = f"{args.dataset}/{destination.name}"
        if destination.exists():
            print(f"[SKIP] {destination}")
            continue

        ok, actual = attempt_download(url, destination, expected)
        if ok:
            # if the source doesn't give a checksum then we record what we observed
            if not expected and actual:
                checks[label] = {"sha256": actual, "url": url, "ts": int(time.time())}
                changed = True
            print(f"[OK] {destination.name}")
        else:
            print(f"[WARN] failed: {url}")

    if changed:
        save_checksums(checks)


if __name__ == "__main__":
    main()