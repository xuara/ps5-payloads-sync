import json
import urllib.request

OFFICIAL_URL = "https://itsplk.github.io/ps5-payloads-mirror/payloads_v2.json"
ATLAS_URL = "https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json"


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


official = fetch_json(OFFICIAL_URL)
atlas = fetch_json(ATLAS_URL)

official_list = official if isinstance(official, list) else official.get("payloads", [])
official_ids = {p.get("id") for p in official_list if p.get("id")}
official_sources = {
    p.get("source", "").rstrip("/").lower() for p in official_list if p.get("source")
}
official_names = {p.get("name", "").lower() for p in official_list if p.get("name")}

filtered_payloads = [
    p
    for p in atlas.get("payloads", [])
    if p.get("id") not in official_ids
    and p.get("source", "").rstrip("/").lower() not in official_sources
    and p.get("name", "").lower() not in official_names
]

output = {
    "name": "Filtered PS5 Payloads Atlas",
    "payloads": filtered_payloads,
}

with open("payloads.json", "w", encoding="utf-8") as f:
    json.dump(output, f, indent=2, ensure_ascii=False)
