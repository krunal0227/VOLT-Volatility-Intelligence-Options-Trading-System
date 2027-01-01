#!/usr/bin/env python3
"""Extract all OptionsDX .7z archives into one directory.

Requires the 7-Zip command-line program (`7z` or `7zz`).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def find_7zip() -> str | None:
    """Return the available 7-Zip executable name."""
    return shutil.which("7z") or shutil.which("7zz")


def extract_archives(source: Path, destination: Path, overwrite: bool) -> int:
    executable = find_7zip()
    if executable is None:
        print("7-Zip was not found. Install 7z or 7zz, then run this script again.")
        return 1

    archives = sorted(source.glob("*.7z"))
    if not archives:
        print(f"No .7z files found in {source}")
        return 1

    destination.mkdir(parents=True, exist_ok=True)
    failures = 0

    for archive in archives:
        print(f"Extracting {archive.name} ...")
        command = [executable, "x", str(archive), f"-o{destination}", "-y"]
        if not overwrite:
            command.append("-aos")

        result = subprocess.run(command, check=False)
        if result.returncode == 0:
            print(f"  done: {archive.name}")
        else:
            failures += 1
            print(f"  failed: {archive.name} (exit code {result.returncode})")

    if failures:
        print(f"Finished with {failures} failed archive(s).")
        return 1

    print(f"Extracted {len(archives)} archive(s) into {destination}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        type=Path,
        help="Folder containing the .7z archives",
    )
    parser.add_argument(
        "destination",
        type=Path,
        help="Folder where extracted files should be written",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite files that already exist",
    )
    args = parser.parse_args()

    if not args.source.is_dir():
        print(f"Source folder does not exist: {args.source}")
        return 1

    return extract_archives(args.source, args.destination, args.overwrite)


if __name__ == "__main__":
    sys.exit(main())
