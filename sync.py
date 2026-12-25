import json
import sys
import urllib.request
from pathlib import Path

OFFICIAL_URL = "https://itsplk.github.io/ps5-payloads-mirror/payloads_v2.json"
ATLAS_URL = "https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json"

OUTPUT_PATH = Path("payloads.json")
USER_AGENT = "ps5-payloads-sync/1.0"
TIMEOUT_SECONDS = 30


def fetch_json(url: str) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_payloads(data: dict | list) -> list[dict]:
    if isinstance(data, list):
        return data
    payloads = data.get("payloads")
    return payloads if isinstance(payloads, list) else []


def norm(value: object) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def norm_url(value: object) -> str:
    return norm(value).rstrip("/")


def main() -> None:
    official_list = extract_payloads(fetch_json(OFFICIAL_URL))
    atlas_list = extract_payloads(fetch_json(ATLAS_URL))

    if not official_list or not atlas_list:
        print(
            f"Aborting: empty feed (official={len(official_list)}, atlas={len(atlas_list)})",
            file=sys.stderr,
        )
        sys.exit(1)

    official_ids = {norm(p.get("id")) for p in official_list if norm(p.get("id"))}
    official_sources = {
        norm_url(p.get("source")) for p in official_list if norm_url(p.get("source"))
    }
    official_names = {norm(p.get("name")) for p in official_list if norm(p.get("name"))}

    filtered = [
        p
        for p in atlas_list
        if norm(p.get("id")) not in official_ids
        and norm_url(p.get("source")) not in official_sources
        and norm(p.get("name")) not in official_names
    ]

    filtered.sort(key=lambda p: (norm(p.get("name")), norm(p.get("id"))))

    output = {
        "name": "Filtered PS5 Payloads Atlas",
        "payloads": filtered,
    }

    OUTPUT_PATH.write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    removed = len(atlas_list) - len(filtered)
    print(
        f"Synced: official={len(official_list)}, atlas={len(atlas_list)}, "
        f"kept={len(filtered)}, removed={removed}"
    )


if __name__ == "__main__":
    main()
