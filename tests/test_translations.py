"""Translation strings must be valid ICU messages for the HA frontend."""

from __future__ import annotations

import json
from pathlib import Path

TRANSLATIONS = (
    Path(__file__).parent.parent / "custom_components" / "solarpaper" / "translations"
)


def _strings(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(value, f"{path}.{key}" if path else key)
    else:
        yield path, node


def test_no_icu_special_characters() -> None:
    """'<' is parsed as a tag (frontend shows INVALID_TAG); "'" is an escape."""
    for file in TRANSLATIONS.glob("*.json"):
        for path, text in _strings(json.loads(file.read_text(encoding="utf-8"))):
            assert "<" not in text, f"{file.name}: {path}"
            assert "'" not in text, f"{file.name}: {path}"
