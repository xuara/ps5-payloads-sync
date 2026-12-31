"""Validate generated payloads.json and icons.json feed integrity."""

import json
import sys
from pathlib import Path

PAYLOADS_PATH = Path("payloads.json")
ICONS_PATH = Path("icons.json")


def load_json(path: Path) -> object:
    """Read and parse a UTF-8 JSON file.

    Args:
        path: Path to the JSON file to load.

    Returns:
        The decoded JSON value.

    Raises:
        FileNotFoundError: If the file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def validate_feeds(
    payloads_path: Path = PAYLOADS_PATH,
    icons_path: Path = ICONS_PATH,
) -> tuple[int, int]:
    """Validate schema types and icon_key references across generated feeds.

    Args:
        payloads_path: Path to ``payloads.json``.
        icons_path: Path to ``icons.json``.

    Returns:
        A tuple of ``(payload_count, icon_count)`` when validation passes.

    Raises:
        TypeError: If top-level keys have invalid types.
        ValueError: If any payload references an ``icon_key`` missing from
            ``icons.json``.
    """
    payloads_doc = load_json(payloads_path)
    icons_doc = load_json(icons_path)

    if not isinstance(payloads_doc, dict) or not isinstance(
        payloads_doc.get("payloads"), list
    ):
        raise TypeError("payloads.json must contain a 'payloads' list")

    if not isinstance(icons_doc, dict) or not isinstance(icons_doc.get("icons"), dict):
        raise TypeError("icons.json must contain an 'icons' dict")

    payloads = payloads_doc["payloads"]
    icons = icons_doc["icons"]

    # Ensure every icon_key in payloads.json resolves to an entry in icons.json.
    dangling = [
        p.get("id")
        for p in payloads
        if isinstance(p, dict) and p.get("icon_key") and p["icon_key"] not in icons
    ]
    if dangling:
        raise ValueError(f"Dangling icon_key references: {dangling}")

    return len(payloads), len(icons)


def main() -> None:
    """Run feed validation and exit non-zero on failure."""
    try:
        payload_count, icon_count = validate_feeds()
    except (FileNotFoundError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"Feed validation failed: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"OK: {payload_count} payloads, {icon_count} icons")


if __name__ == "__main__":
    main()
