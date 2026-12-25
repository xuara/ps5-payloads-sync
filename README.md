# ps5-payloads-sync

![Unique Visitors Badge](https://img.shields.io/endpoint?url=https%3A%2F%2Fhits.dwyl.com%2Fxuara%2Fps5-payloads-sync.json%3Fshow%3Dunique&style=for-the-badge&logo=github&logoColor=white&label=Unique%20Visitors&labelColor=2D1B4E&color=6E40C9)
[![Visitors](https://api.visitorbadge.io/api/combined?path=xuara%2Fps5-payloads-sync&label=visitors%20daily%2Ftotal&labelColor=%232d1b4e&countColor=%236e40c9&style=plastic&labelStyle=upper)](https://visitorbadge.io/status?path=xuara%2Fps5-payloads-sync)

Automated, deduplicated custom payload repository feed for **PS5 Payload Manager (`pldmgr`)**.

This repository filters [`lucaszhongsj/ps5-payloads-atlas`](https://github.com/lucaszhongsj/ps5-payloads-atlas) against the official [`itsPLK/ps5-payloads-mirror`](https://github.com/itsPLK/ps5-payloads-mirror) (`payloads_v2.json`) catalog and publishes only non-duplicate entries to `payloads.json`.

> **Metadata only.** No payload binaries are hosted here. Every entry in `payloads.json` links directly to its upstream release and remains the work of its respective author.

## Quick Start (`pldmgr`)

1. Open the Payload Manager web dashboard from a browser on your PC or phone.
2. Go to **Settings → Manage Sources → Add Source**.
3. If third-party repositories are disabled, enable them in **Settings**.
4. Paste this URL:

   ```text
   https://raw.githubusercontent.com/xuara/ps5-payloads-sync/main/payloads.json
   ```

## How It Works

A scheduled GitHub Actions workflow (`.github/workflows/sync.yaml`) runs `sync.py` 3 times daily at `06:15`, `14:15`, and `23:15` **UTC** (`15 6,14,23 * * *`) to land shortly after Atlas's scheduled rebuilds, and can also be triggered manually via `workflow_dispatch`.

1. **Fetch both catalogs** (stdlib-only, no third-party Python dependencies):
   - Official (excluded): `https://itsplk.github.io/ps5-payloads-mirror/payloads_v2.json`
   - Atlas (filtered): `https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json`
2. **Deduplicate entries** from Atlas if any of the following match an entry in the official catalog (case-insensitive, trimmed):
   - `id`
   - `source` URL (trailing slashes removed)
   - `name`
   - Canonical repository key (`host/owner/repo`, stripping `/releases` suffixes and `.git`)
3. **Fetch author icons**: For each remaining GitHub-hosted payload, `sync.py` fetches the repository owner's avatar (`64px` / `48px` / `32px`), validates the image MIME type, encodes it as a `data:` URI under 12,288 characters, and writes a content-hashed map to `icons.json`.
4. **Commit only on changes**: If `payloads.json` or `icons.json` changes, `github-actions[bot]` commits and pushes the updated files to `main`.

## Repository Files

| File                          | Purpose                                                                                                                 |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `sync.py`                     | Fetches both JSON feeds, deduplicates entries, builds author-avatar icons, and writes `payloads.json` and `icons.json`. |
| `payloads.json`               | Generated catalog consumed by `pldmgr` (includes a content-hashed `icons_url`).                                         |
| `icons.json`                  | Generated map of SHA-256 icon hashes to base64 image `data:` URIs.                                                      |
| `.github/workflows/sync.yaml` | Scheduled GitHub Actions workflow (`ubuntu-latest`, Python `3.14`, Node.js 24 actions).                                 |

## Notes & Caveats

- **SHA-256 Git repository:** This repo uses Git's `sha256` object format (`--object-format=sha256`). The workflow uses `actions/checkout@v7` with `GIT_DEFAULT_HASH: sha256` and `actions/setup-python@v7` so checkout and Node.js 24 execution work cleanly.
- **Icons:** Upstream Atlas entries omit icons, so `sync.py` generates `icons.json` from each payload author's GitHub avatar (matching the official mirror's convention) and appends a content hash to `icons_url` (`icons.json?v=<hash>`) to bust `pldmgr`'s 7-day cache when icons change.
- **Unlisted payloads:** Payloads without a public `pldmgr` JSON feed must be imported manually or added explicitly to a custom feed.
