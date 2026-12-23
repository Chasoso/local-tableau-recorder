#!/usr/bin/env python3
"""Build a distributable archive without local pairing credentials."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
VERSION = "1.6.0"
PACKAGE = ROOT / "extension" / "local.tableau.recorder"
OUTPUT = ROOT / "dist" / f"TableauRecorder-{VERSION}.zip"
FILES = (
    "Install.command",
    "Start.command",
    "Install.cmd",
    "Install.ps1",
    "Start.cmd",
    "recorder_bridge.py",
    "README.md",
)


def main():
    OUTPUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, f"TableauRecorder/{name}")
        for path in sorted(PACKAGE.rglob("*")):
            if not path.is_file() or path.name in (".DS_Store", "pair.js"):
                continue
            archive.write(path, Path("TableauRecorder") / path.relative_to(ROOT))
    print(OUTPUT)


if __name__ == "__main__":
    main()
