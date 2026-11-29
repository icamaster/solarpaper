"""Build the Larapaper / TRMNL recipe zip from trmnl/src.

    python scripts/build_recipe.py        -> dist/solarpaper-recipe.zip

The zip holds the files of trmnl/src at its root (settings.yml and the
.liquid templates), the layout trmnlp and Larapaper's "Import recipe" use.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "trmnl" / "src"
DIST = ROOT / "dist"


def main() -> None:
    version = json.loads(
        (ROOT / "custom_components" / "solarpaper" / "manifest.json").read_text()
    )["version"]
    DIST.mkdir(exist_ok=True)
    out = DIST / "solarpaper-recipe.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(SRC.iterdir()):
            if path.is_file():
                zf.write(path, path.name)
    names = ", ".join(zipfile.ZipFile(out).namelist())
    print(f"wrote {out} (v{version}): {names}")


if __name__ == "__main__":
    main()
