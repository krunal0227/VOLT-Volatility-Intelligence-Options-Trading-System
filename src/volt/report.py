"""Command line entry point for VOLT report."""
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from volt.layout import CHECKS, ROOT
from volt.reporting.dashboard import render
from volt.orchestration.pipeline import checksum, write_manifest


def refresh():
    """Record the renderer and web assets used without changing research hashes."""
    render()
    path = CHECKS / "configuration.json"
    config = json.loads(path.read_text())
    for name in config["code"]:
        if name.startswith("src/volt/website/") or name == "src/volt/report.py":
            config["code"][name] = checksum(ROOT / name)
    path.write_text(json.dumps(config, indent=2))
    write_manifest()


if __name__ == "__main__":
    refresh()
