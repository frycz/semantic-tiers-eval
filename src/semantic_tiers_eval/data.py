"""The warehouse file: too big for git, so it is a release asset, checked against data/warehouse.sha256.

uv run ste fetch-data downloads it. ask and batch refuse to run on a warehouse whose sha256 is not the expected one,
because the answer key was computed on that exact build."""

import argparse
import hashlib
import sys
import urllib.request
from functools import cache
from pathlib import Path

from semantic_tiers_eval import runlog

WAREHOUSE = "warehouse.duckdb"
CHECKSUM = "warehouse.sha256"
URL = "https://github.com/frycz/semantic-tiers-eval/releases/download/data-v1/warehouse.duckdb"


@cache
def _sha256(path: Path, mtime: float) -> str:  # the mtime is in the key so a replaced file is hashed again
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def warehouse_sha256(data_dir: Path) -> str | None:
    path = (data_dir / WAREHOUSE).resolve()
    return _sha256(path, path.stat().st_mtime) if path.exists() else None


def expected_sha256(data_dir: Path) -> str:
    return (data_dir / CHECKSUM).read_text().split()[0]


def warehouse_problem(data_dir: Path) -> str | None:
    """Why the warehouse cannot be used, or None when it is the expected build."""
    actual = warehouse_sha256(data_dir)
    if actual is None:
        return f"No warehouse at {data_dir / WAREHOUSE}. Download it with: uv run ste fetch-data"
    if actual != expected_sha256(data_dir):
        return (f"{data_dir / WAREHOUSE} is not the build the answer key was computed on (sha256 {actual[:12]}, expected "
                f"{expected_sha256(data_dir)[:12]}). Download it again with: uv run ste fetch-data")
    return None


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--data-dir", type=Path, default=runlog.DEFAULT_DATA_DIR, help="where the warehouse goes (default data/)")
    p.add_argument("--url", default=URL, help="where to download it from")


def run(args: argparse.Namespace) -> None:
    if warehouse_problem(args.data_dir) is None:
        print(f"{args.data_dir / WAREHOUSE} is already the expected build.")
        return
    part = args.data_dir / f"{WAREHOUSE}.part"
    print(f"Downloading {args.url} ...")
    urllib.request.urlretrieve(args.url, part)
    part.replace(args.data_dir / WAREHOUSE)
    if problem := warehouse_problem(args.data_dir):
        sys.exit(problem)
    print(f"Saved {args.data_dir / WAREHOUSE}, sha256 checked.")
