# ps5-payloads-sync

Automated, deduplicated custom payload repository feed for **PS5 Payload Manager (`pldmgr`)**.

This repository filters [`lucaszhongsj/ps5-payloads-atlas`](https://github.com/lucaszhongsj/ps5-payloads-atlas) against the official [`itsPLK/ps5-payloads-mirror`](https://github.com/itsPLK/ps5-payloads-mirror) catalog and publishes only non-duplicate entries to `payloads.json`.

> **Metadata only.** No payload binaries are hosted here. Every entry in `payloads.json` links directly to its upstream release and remains the work of its respective author.

## Quick Start (`pldmgr`)

1. Open the Payload Manager web dashboard from a browser on your PC or phone.
2. Go to **Settings → Manage Sources → Add Source**.
3. If third-party repositories are disabled, enable them in **Settings**.
4. Paste this URL:

```text
[https://raw.githubusercontent.com/xuara/ps5-payloads-sync/main/payloads.json](https://raw.githubusercontent.com/xuara/ps5-payloads-sync/main/payloads.json)
```

## How It Works

A scheduled GitHub Actions workflow (`.github/workflows/sync.yaml`) runs `sync.py` every 6 hours (`0 */6 * * *`) and can also be triggered manually via `workflow_dispatch`.

1. **Fetch both catalogs** (no third-party Python dependencies required):
   - Official (excluded): `https://itsplk.github.io/ps5-payloads-mirror/payloads.json`
   - Atlas (filtered): `https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json`
2. **Deduplicate entries** from Atlas if any of the following match an entry in the official catalog:
   - `id`
   - `source` URL (normalized: trailing slash removed, lowercased)
   - `name` (lowercased)
3. **Commit only on changes**: If `payloads.json` changes, `github-actions[bot]` commits and pushes the updated file to `main`.

## Repository Files

| File                          | Purpose                                                                                 |
| ----------------------------- | --------------------------------------------------------------------------------------- |
| `sync.py`                     | Fetches both JSON feeds, deduplicates entries, and writes `payloads.json`.              |
| `payloads.json`               | Generated catalog consumed by `pldmgr`.                                                 |
| `.github/workflows/sync.yaml` | Scheduled GitHub Actions workflow (`ubuntu-latest`, Python `3.12`, Node.js 24 actions). |

## Notes & Caveats

- **SHA-256 Git repository:** This repo uses Git's `sha256` object format (`--object-format=sha256`). The workflow uses `actions/checkout@v6` with `GIT_DEFAULT_HASH: sha256` and `actions/setup-python@v7` so checkout and Node.js 24 execution work cleanly.
- **Icons:** Upstream Atlas entries omit `icons_url` and `icon_key`, so filtered payloads appear without custom icons in `pldmgr`.
- **Unlisted payloads:** Payloads without a public `pldmgr` JSON feed (such as `LeonidaLoader`) must be imported manually or added explicitly to a custom feed.

## Local Workflow (WSL / Git)

Because `github-actions[bot]` commits updated `payloads.json` files directly to `main`, configure rebase pulls locally so pushes stay clean:

```bash
git config pull.rebase true
```

To test the sync script locally:

```bash
python3 sync.py
```

To push changes after an Action run:

```bash
git pull --rebase
git push
```
