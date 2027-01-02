"""Validate generated payloads.json and icons.json feed integrity."""

import json
import sys
from pathlib import Path

PAYLOADS_PATH = Path("payloads.json")
ICONS_PATH = Path("icons.json")
REQUIRED_PAYLOAD_FIELDS = ("id", "name", "url", "version", "source")
# pldmgr rejects icon data URIs >= 12,288 characters for WebKit compatibility.
MAX_ICON_URI_CHARS = 12_288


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


def _validate_icons(icons: dict) -> None:
    """Verify every icon entry is a valid, size-bounded image data URI.

    Args:
        icons: Mapping of icon keys to data URI strings from ``icons.json``.

    Raises:
        TypeError: If any icon key or value is not a string.
        ValueError: If any icon URI is not an image data URI or exceeds
            ``MAX_ICON_URI_CHARS``.
    """
    for key, uri in icons.items():
        if not isinstance(key, str) or not isinstance(uri, str):
            raise TypeError("icons.json entries must map string keys to strings")
        if not uri.startswith("data:image/"):
            raise ValueError(f"Icon {key!r} is not a data:image/ URI")
        if len(uri) >= MAX_ICON_URI_CHARS:
            raise ValueError(
                f"Icon {key!r} exceeds {MAX_ICON_URI_CHARS} chars ({len(uri)})"
            )


def _validate_payloads(payloads: list, icons: dict) -> None:
    """Verify required fields, unique IDs, and icon_key references.

    Args:
        payloads: List of payload records from ``payloads.json``.
        icons: Validated icon mapping from ``icons.json``.

    Raises:
        TypeError: If any payload record is not a dictionary.
        ValueError: If required fields are missing/empty, IDs repeat, or an
            ``icon_key`` does not exist in ``icons.json``.
    """
    seen_ids: set[str] = set()
    dangling: list[str] = []

    for index, payload in enumerate(payloads):
        if not isinstance(payload, dict):
            raise TypeError(f"Payload at index {index} must be a dict")

        # Confirm core fields required by pldmgr and sync.py are non-empty.
        for field in REQUIRED_PAYLOAD_FIELDS:
            val = payload.get(field)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(
                    f"Payload at index {index} missing non-empty {field!r}"
                )

        # Normalize IDs case-insensitively to catch accidental duplicates.
        pid = payload["id"].strip().lower()
        if pid in seen_ids:
            raise ValueError(f"Duplicate payload id: {payload['id']!r}")
        seen_ids.add(pid)

        # Track any icon_key that fails to resolve in icons.json.
        icon_key = payload.get("icon_key")
        if icon_key and icon_key not in icons:
            dangling.append(payload["id"])

    if dangling:
        raise ValueError(f"Dangling icon_key references: {dangling}")


def validate_feeds(
    payloads_path: Path = PAYLOADS_PATH,
    icons_path: Path = ICONS_PATH,
) -> tuple[int, int]:
    """Validate schema types, required fields, IDs, and icon integrity.

    Args:
        payloads_path: Path to ``payloads.json``.
        icons_path: Path to ``icons.json``.

    Returns:
        A tuple of ``(payload_count, icon_count)`` when validation passes.

    Raises:
        TypeError: If top-level keys or entries have invalid types.
        ValueError: If required fields are missing, IDs repeat, icons are
            invalid/oversized, or any ``icon_key`` is missing from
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

    _validate_icons(icons)
    _validate_payloads(payloads, icons)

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
