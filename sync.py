"""Build a deduplicated pldmgr payload catalog, icons.json, and README table.

This module fetches the PS5 Payloads Atlas catalog, excludes entries that
already exist in the official itsPLK/ps5-payloads-mirror v2 catalog, fetches
GitHub owner avatars for remaining entries as inline data URIs, writes
``payloads.json`` and ``icons.json`` with deterministic ordering and a
content-hashed ``icons_url`` query parameter to bust client caches, and updates
the generated payload list in ``README.md``.
"""

import base64
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

OFFICIAL_URL = "https://itsplk.github.io/ps5-payloads-mirror/payloads_v2.json"
ATLAS_URL = "https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json"

OUTPUT_PATH = Path("payloads.json")
ICONS_PATH = Path("icons.json")
README_PATH = Path("README.md")
STATS_START = "<!-- STATS_START -->"
STATS_END = "<!-- STATS_END -->"
PAYLOADS_START = "<!-- PAYLOADS_START -->"
PAYLOADS_END = "<!-- PAYLOADS_END -->"
DESCRIPTION_LIMIT = 110
USER_AGENT = "ps5-payloads-sync/1.0"
TIMEOUT_SECONDS = 30
# pldmgr rejects icon data URIs >= 12,288 characters for WebKit compatibility.
MAX_ICON_URI_CHARS = 12_288
GITHUB_OWNER_RE = re.compile(r"github\.com/([^/]+)/", re.IGNORECASE)
SCHEME = "https"
ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg"}
REPO_KEY_RE = re.compile(r"^https?://([^/]+)/([^/]+)/([^/?#]+)", re.IGNORECASE)


def fetch_response(url: str) -> tuple[bytes, str]:
    """Fetch raw bytes and the parsed MIME content type from a URL.

    Args:
        url: The HTTP(S) URL to retrieve.

    Returns:
        A tuple of ``(raw_bytes, content_type)``, where ``content_type`` is
        the lowercase MIME type parsed from the response headers.

    Raises:
        urllib.error.URLError: If the request fails or returns an HTTP error.
        TimeoutError: If the request exceeds ``TIMEOUT_SECONDS``.
        OSError: If a lower-level socket or network error occurs.
    """
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        return resp.read(), resp.headers.get_content_type()


def fetch_json(url: str) -> dict | list:
    """Fetch and decode a UTF-8 JSON document from a URL.

    Args:
        url: The HTTP(S) URL pointing to a JSON resource.

    Returns:
        The decoded JSON object (typically a ``dict`` or ``list``).

    Raises:
        urllib.error.URLError: If the request fails or returns an HTTP error.
        TimeoutError: If the request exceeds ``TIMEOUT_SECONDS``.
        json.JSONDecodeError: If the response body is not valid JSON.
        UnicodeDecodeError: If the response body is not valid UTF-8.
    """
    raw, _ = fetch_response(url)
    return json.loads(raw.decode("utf-8"))


def extract_payloads(data: dict | list) -> list[dict]:
    """Extract the list of payload records from a decoded catalog document.

    Args:
        data: A decoded JSON catalog, either a bare list of payload dicts or
            a wrapper dict containing a ``"payloads"`` list.

    Returns:
        A list of payload dictionaries, or an empty list if none are present.
    """
    if isinstance(data, list):
        return data
    payloads = data.get("payloads")
    return payloads if isinstance(payloads, list) else []


def norm(value: object) -> str:
    """Normalize a string value for case-insensitive comparison.

    Args:
        value: Arbitrary JSON field value (may be ``None`` or non-string).

    Returns:
        The stripped, lowercased string, or ``""`` if ``value`` is not a
        ``str``.
    """
    return value.strip().lower() if isinstance(value, str) else ""


def norm_url(value: object) -> str:
    """Normalize a URL string for comparison.

    Args:
        value: Arbitrary JSON field value representing a URL.

    Returns:
        The stripped, lowercased URL with trailing slashes removed, or ``""``
        if ``value`` is not a ``str``.
    """
    return norm(value).rstrip("/")


def github_owner(payload: dict) -> str | None:
    """Extract the GitHub owner name from a payload's ``source`` or ``url``.

    Args:
        payload: A payload metadata dictionary.

    Returns:
        The GitHub username or organization name if matched, otherwise
        ``None``.
    """
    for field in ("source", "url"):
        val = payload.get(field)
        if isinstance(val, str):
            match = GITHUB_OWNER_RE.search(val)
            if match:
                return match.group(1)
    return None


def canonical_repo(payload: dict) -> str:
    """Return a normalized ``host/owner/repo`` key for a payload.

    Strips ``/releases`` suffixes, ``.git`` extensions, query strings, and
    fragments so repository links from different catalogs match reliably.

    Args:
        payload: A payload metadata dictionary.

    Returns:
        A lowercase ``"host/owner/repo"`` string if matched, otherwise
        ``""``.
    """
    for field in ("source", "url"):
        val = payload.get(field)
        if isinstance(val, str):
            match = REPO_KEY_RE.match(val.strip())
            if match:
                host, owner, repo = match.groups()
                repo = repo.removesuffix(".git")
                return f"{host}/{owner}/{repo}".lower()
    return ""


def fetch_owner_icon_uri(owner: str) -> str | None:
    """Fetch a GitHub owner avatar as an allowlisted base64 data URI.

    Attempts sizes 64, 48, and 32 pixels in order so the encoded data URI
    remains strictly below ``MAX_ICON_URI_CHARS``.

    Args:
        owner: GitHub username or organization whose avatar should be fetched.

    Returns:
        A ``data:<mime>;base64,...`` URI string if a valid, allowlisted image
        fits within ``MAX_ICON_URI_CHARS``, otherwise ``None``.

    Raises:
        urllib.error.URLError: If fetching the avatar fails.
        TimeoutError: If fetching the avatar times out.
        OSError: If a lower-level network error occurs.
    """
    for size in (64, 48, 32):
        avatar_url = f"{SCHEME}://github.com/{owner}.png?size={size}"
        raw, content_type = fetch_response(avatar_url)
        if content_type not in ALLOWED_IMAGE_TYPES:
            return None
        b64 = base64.b64encode(raw).decode("ascii")
        uri = f"data:{content_type};base64,{b64}"
        if len(uri) < MAX_ICON_URI_CHARS:
            return uri
    return None


def load_existing_icons() -> dict[str, str]:
    """Load the previously written ``icons.json`` as a fallback cache.

    Returns:
        A mapping of icon content hashes to data URIs, or an empty dict if
        the file is missing, unreadable, or invalid.
    """
    if not ICONS_PATH.exists():
        return {}
    try:
        data = json.loads(ICONS_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            icons = data.get("icons")
            return icons if isinstance(icons, dict) else {}
        return {}
    except (json.JSONDecodeError, OSError):
        return {}


def _replace_readme_block(content: str, start: str, end: str, body: str) -> str:
    """Replace content between HTML comment markers while keeping the markers.

    Args:
        content: Full existing ``README.md`` text.
        start: Opening HTML comment marker.
        end: Closing HTML comment marker.
        body: Replacement Markdown text placed between the markers.

    Returns:
        Updated README text with the marker block replaced.

    Raises:
        ValueError: If either marker is missing from ``content``.
    """
    if start not in content or end not in content:
        raise ValueError(f"Missing README markers: {start} / {end}")
    pattern = f"{re.escape(start)}.*?{re.escape(end)}"
    return re.sub(
        pattern,
        lambda _: f"{start}\n{body}\n{end}",
        content,
        count=1,
        flags=re.DOTALL,
    )


def _format_repo_link(payload: dict) -> str:
    """Format a payload's ``source`` URL as a short Markdown link.

    Args:
        payload: A payload metadata dictionary.

    Returns:
        A Markdown link such as ``[owner/repo](url)``, or ``"-"`` if empty.
    """
    for field in ("source", "url"):
        val = payload.get(field)
        if isinstance(val, str) and val.strip():
            cleaned = val.strip().rstrip("/")
            match = REPO_KEY_RE.match(cleaned)
            if match:
                _, owner, repo = match.groups()
                repo = repo.removesuffix(".git")
                return f"[{owner}/{repo}]({cleaned})"
            return f"[{cleaned}]({cleaned})"
    return "-"


def build_readme_stats(payloads: list[dict]) -> str:
    """Build the summary count and category breakdown line for ``README.md``.

    Args:
        payloads: Filtered payload entry dictionaries.

    Returns:
        Single-line Markdown summary of total count and categories.
    """
    counts = Counter((p.get("category") or "Uncategorized").strip() for p in payloads)
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    categories = ", ".join(f"{name} {count}" for name, count in ordered)
    return f"**{len(payloads)} payloads**: Categories: {categories}."


def build_readme_table(payloads: list[dict]) -> str:
    """Build the Markdown table of included payloads for ``README.md``.

    Args:
        payloads: Filtered payload entry dictionaries sorted for output.

    Returns:
        Complete Markdown table string.
    """
    lines = [
        "| Source | Version | Category | Description | Updated |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in payloads:
        source = _format_repo_link(item)
        version_raw = str(item.get("version") or "").strip()
        version = f"`{version_raw}`" if version_raw else "-"
        category = str(item.get("category") or "-").strip() or "-"
        desc_raw = " ".join(str(item.get("description") or "").split())
        desc_raw = desc_raw.replace("|", "\\|")
        if len(desc_raw) > DESCRIPTION_LIMIT:
            desc_raw = f"{desc_raw[: DESCRIPTION_LIMIT - 3].rstrip()}..."
        desc = desc_raw or "-"
        updated_raw = str(item.get("last_update") or "").strip()
        updated = f"`{updated_raw.split('T')[0]}`" if updated_raw else "-"
        lines.append(f"| {source} | {version} | {category} | {desc} | {updated} |")
    return "\n".join(lines)


def update_readme(payloads: list[dict]) -> bool:
    """Update the dynamic payload stats and table sections in ``README.md``.

    Args:
        payloads: Filtered payload entry dictionaries written to
            ``payloads.json``.

    Returns:
        ``True`` if ``README.md`` was modified on disk, otherwise ``False``.

    Raises:
        FileNotFoundError: If ``README_PATH`` does not exist.
        ValueError: If required HTML comment markers are missing.
    """
    original = README_PATH.read_text(encoding="utf-8")
    updated = _replace_readme_block(
        original,
        STATS_START,
        STATS_END,
        build_readme_stats(payloads),
    )
    updated = _replace_readme_block(
        updated,
        PAYLOADS_START,
        PAYLOADS_END,
        build_readme_table(payloads),
    )
    if updated == original:
        return False
    README_PATH.write_text(updated, encoding="utf-8")
    return True


def main() -> None:
    """Fetch catalogs, deduplicate, attach author icons, and write outputs.

    Exits with status code ``1`` without overwriting existing output files if
    either upstream catalog is empty.
    """
    official_list = extract_payloads(fetch_json(OFFICIAL_URL))
    atlas_list = extract_payloads(fetch_json(ATLAS_URL))

    # Avoid overwriting the live feed if either upstream returns empty data.
    if not official_list or not atlas_list:
        print(
            "Aborting: empty feed "
            f"(official={len(official_list)}, atlas={len(atlas_list)})",
            file=sys.stderr,
        )
        sys.exit(1)

    official_ids = {norm(p.get("id")) for p in official_list if norm(p.get("id"))}
    official_sources = {
        norm_url(p.get("source")) for p in official_list if norm_url(p.get("source"))
    }
    official_names = {norm(p.get("name")) for p in official_list if norm(p.get("name"))}
    official_repos = {canonical_repo(p) for p in official_list if canonical_repo(p)}

    filtered = [
        dict(p)
        for p in atlas_list
        if norm(p.get("id")) not in official_ids
        and norm_url(p.get("source")) not in official_sources
        and norm(p.get("name")) not in official_names
        and canonical_repo(p) not in official_repos
    ]

    # Keep deterministic ordering so upstream reordering won't cause churn.
    filtered.sort(key=lambda p: (norm(p.get("name")), norm(p.get("id"))))

    existing_icons = load_existing_icons()
    owner_to_key: dict[str, str] = {}
    new_icons: dict[str, str] = {}

    for payload in filtered:
        owner = github_owner(payload)
        if not owner:
            continue
        owner_lc = owner.lower()
        if owner_lc not in owner_to_key:
            try:
                uri = fetch_owner_icon_uri(owner)
                if uri:
                    # Content-hash key lets multiple payloads share one entry.
                    key = hashlib.sha256(uri.encode("utf-8")).hexdigest()
                    owner_to_key[owner_lc] = key
                    new_icons[key] = uri
                else:
                    owner_to_key[owner_lc] = ""
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                print(f"Skipping icon for {owner}: {exc}", file=sys.stderr)
                owner_to_key[owner_lc] = ""
        key = owner_to_key[owner_lc]
        if key:
            payload["icon_key"] = key

    icons_out = dict(sorted(new_icons.items())) if new_icons else existing_icons
    icons_payload = {"icons": icons_out}
    icons_text = json.dumps(icons_payload, indent=2, ensure_ascii=False) + "\n"
    ICONS_PATH.write_text(icons_text, encoding="utf-8")

    # Hash icons.json to bust pldmgr's 7-day cache only when icons change.
    icons_version = hashlib.sha256(icons_text.encode("utf-8")).hexdigest()[:12]
    output = {
        "name": "Filtered PS5 Payloads Atlas",
        "icons_url": f"icons.json?v={icons_version}",
        "payloads": filtered,
    }
    OUTPUT_PATH.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    readme_updated = update_readme(filtered)
    with_icons = sum(1 for p in filtered if p.get("icon_key"))
    removed = len(atlas_list) - len(filtered)
    print(
        f"Synced: official={len(official_list)}, atlas={len(atlas_list)}, "
        f"kept={len(filtered)}, removed={removed}, "
        f"icons={len(icons_out)} ({with_icons}/{len(filtered)} payloads), "
        f"readme_updated={readme_updated}"
    )


if __name__ == "__main__":
    main()
