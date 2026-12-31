"""Unit tests for sync.py catalog filtering, icon extraction, and README."""

import sys
import tempfile
import unittest
from pathlib import Path

# Allow running tests directly from the repository root without packaging.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import sync


class TestSyncHelpers(unittest.TestCase):
    """Verify pure helper functions used by the sync pipeline."""

    def test_extract_payloads_list_and_dict(self) -> None:
        """Accept both bare list feeds and wrapped dict feeds."""
        items = [{"id": "a"}]
        # Bare list input should pass through unchanged.
        self.assertEqual(sync.extract_payloads(items), items)
        # Wrapped dict input should unwrap the "payloads" list.
        self.assertEqual(sync.extract_payloads({"payloads": items}), items)
        # Missing or malformed "payloads" fields should safely return empty.
        self.assertEqual(sync.extract_payloads({"payloads": "bad"}), [])
        self.assertEqual(sync.extract_payloads({}), [])

    def test_extract_icons_filters_invalid_entries(self) -> None:
        """Keep only string-to-string icon mappings under the icons key."""
        raw = {"icons": {"abc": "data:image/png;base64,AA==", "bad": 123}}
        # Non-string icon values must be dropped to keep icons.json valid.
        self.assertEqual(
            sync.extract_icons(raw),
            {"abc": "data:image/png;base64,AA=="},
        )
        # Unexpected top-level or nested shapes should return an empty dict.
        self.assertEqual(sync.extract_icons([]), {})
        self.assertEqual(sync.extract_icons({"icons": []}), {})

    def test_norm_and_norm_url(self) -> None:
        """Normalize strings safely across None and non-string values."""
        self.assertEqual(sync.norm("  HeLLo  "), "hello")
        # Non-string JSON values should normalize to empty strings.
        self.assertEqual(sync.norm(None), "")
        self.assertEqual(sync.norm(42), "")
        # URL normalization should strip whitespace, case, and trailing slashes.
        self.assertEqual(
            sync.norm_url("  https://Example.com/Repo/// "),
            "https://example.com/repo",
        )

    def test_canonical_repo(self) -> None:
        """Strip /releases, .git, query strings, and fragments."""
        cases = [
            (
                {"source": "https://github.com/Owner/Repo/releases"},
                "github.com/owner/repo",
            ),
            (
                {"source": "https://github.com/Owner/Repo.git?foo=1#bar"},
                "github.com/owner/repo",
            ),
            # Fall back to "url" when "source" is absent (e.g., non-GitHub host).
            (
                {"url": "https://codeberg.org/User/Tool"},
                "codeberg.org/user/tool",
            ),
            ({}, ""),
        ]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                self.assertEqual(sync.canonical_repo(payload), expected)

    def test_build_readme_stats(self) -> None:
        """Sort categories by count descending, then name ascending."""
        payloads = [
            {"category": "Tools"},
            {"category": "Games"},
            {"category": "Tools"},
            # Missing category should fall back to "Uncategorized".
            {},
        ]
        self.assertEqual(
            sync.build_readme_stats(payloads),
            "**4 payloads**: Categories: Tools 2, Games 1, Uncategorized 1.",
        )

    def test_build_readme_table(self) -> None:
        """Escape pipes, truncate descriptions, and trim ISO timestamps."""
        long_desc = "a" * (sync.DESCRIPTION_LIMIT + 20)
        payloads = [
            {
                "source": "https://github.com/Owner/MyRepo",
                "version": "v1.2.3",
                "category": "Games",
                "description": f"foo | bar {long_desc}",
                "last_update": "2026-12-31T12:34:56Z",
            },
            # Empty payload entry should render "-" placeholders cleanly.
            {},
        ]
        table = sync.build_readme_table(payloads)
        lines = table.splitlines()
        # Expect header row, separator row, and 2 data rows.
        self.assertEqual(len(lines), 4)
        self.assertIn("[Owner/MyRepo](https://github.com/Owner/MyRepo)", lines[2])
        self.assertIn("`v1.2.3`", lines[2])
        self.assertIn("foo \\| bar", lines[2])
        self.assertIn("... |", lines[2])
        self.assertIn("`2026-12-31`", lines[2])
        self.assertEqual(lines[3], "| - | - | - | - | - |")

    def test_update_readme_idempotent_and_missing_markers(self) -> None:
        """Update markers idempotently and raise when markers are missing."""
        # Use a temporary file so tests never touch the live README.md.
        with tempfile.TemporaryDirectory() as tmpdir:
            readme = Path(tmpdir) / "README.md"
            readme.write_text(
                "Header\n"
                f"{sync.STATS_START}\n{sync.STATS_END}\n"
                f"{sync.PAYLOADS_START}\n{sync.PAYLOADS_END}\n"
                "Footer\n",
                encoding="utf-8",
            )
            payloads = [
                {
                    "source": "https://github.com/Owner/Repo",
                    "version": "v1.0.0",
                    "category": "Tools",
                    "description": "Test item",
                    "last_update": "2026-12-31T00:00:00Z",
                }
            ]
            orig_path = sync.README_PATH
            try:
                sync.README_PATH = readme
                # First call writes updates; second identical call is a no-op.
                self.assertTrue(sync.update_readme(payloads))
                self.assertFalse(sync.update_readme(payloads))
                content = readme.read_text(encoding="utf-8")
                # Prose outside HTML comment markers must remain untouched.
                self.assertTrue(content.startswith("Header\n"))
                self.assertTrue(content.endswith("Footer\n"))
                self.assertIn("**1 payloads**: Categories: Tools 1.", content)

                # Missing markers must fail loudly rather than corrupting README.
                readme.write_text("No markers here\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    sync.update_readme(payloads)
            finally:
                # Always restore module-level README_PATH even if an assert fails.
                sync.README_PATH = orig_path


if __name__ == "__main__":
    unittest.main()
