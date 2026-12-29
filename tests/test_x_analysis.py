import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "plugins/x-analysis/skills/x-analysis/scripts"


def load_script(name: str):
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"x_analysis_{name}", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def run_cli(script_name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / f"{script_name}.py"), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class FetchPublicXTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("fetch_public_x")

    def test_parses_x_urls_and_rejects_non_x_or_file_schemes(self):
        self.assertEqual(
            self.mod.parse_x_target("https://x.com/syseng_dev/status/1900000000000000002?s=20"),
            ("syseng_dev", "1900000000000000002"),
        )
        self.assertEqual(
            self.mod.parse_x_target("https://twitter.com/alice/statuses/1234567890"),
            ("alice", "1234567890"),
        )
        self.assertEqual(self.mod.parse_x_target("1900000000000000002"), ("i", "1900000000000000002"))

        for bad in ("file:///etc/passwd", "https://example.com/status/123", "https://x.com/alice"):
            with self.assertRaises(ValueError):
                self.mod.parse_x_target(bad)

    def test_walks_parent_self_thread_and_stops_on_other_author_by_default(self):
        fixtures = {
            "100": {
                "id": "100",
                "text": "Other author starter",
                "author": {"screen_name": "other_user", "name": "Other"},
            },
            "200": {
                "id": "200",
                "text": "Thread post 1",
                "author": {"screen_name": "alice", "name": "Alice"},
                "replying_to_status": "100",
                "replying_to": "other_user",
            },
            "201": {
                "id": "201",
                "text": "Thread post 2",
                "author": {"screen_name": "alice", "name": "Alice"},
                "replying_to_status": "200",
                "replying_to": "alice",
            },
        }

        def fake_fetch(_handle: str, status_id: str, timeout: int = 15):
            return fixtures[status_id], "fxtwitter"

        with patch.object(self.mod, "fetch_single_public_post", side_effect=fake_fetch):
            bundle = self.mod.fetch_public_thread("https://x.com/alice/status/201", same_author_only=True)
            self.assertEqual([p["id"] for p in bundle["posts"]], ["200", "201"])
            self.assertTrue(any("other_user" in g for g in bundle["gaps"]))

            full_bundle = self.mod.fetch_public_thread("https://x.com/alice/status/201", same_author_only=False)
            self.assertEqual([p["id"] for p in full_bundle["posts"]], ["100", "200", "201"])

    def test_preserves_blocked_error_when_fallback_provider_hits_network_error(self):
        side_effects = [
            self.mod.BlockedXError("HTTP 403 blocked", status_id="999", http_status=403, code="http-403"),
            RuntimeError("Network error fetching vxtwitter: timed out"),
        ]
        with patch.object(self.mod, "_http_get_json", side_effect=side_effects):
            with self.assertRaises(self.mod.BlockedXError) as ctx:
                self.mod.fetch_single_public_post("alice", "999")
            self.assertEqual(ctx.exception.code, "http-403")


class XEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("x_evidence")

    def test_orders_thread_collects_post_and_quote_media_and_rejects_auth(self):
        # 의도적으로 역순 입력을 넣어 replyToId 기반 정렬을 검증한다.
        raw_bundle = {
            "providers": ["fxtwitter"],
            "posts": [
                {
                    "id": "1900000000000000002",
                    "text": "2/ Benchmark scripts: https://example.com/bench?utm_source=x",
                    "created_at": "2026-03-18T14:25:00+0900",
                    "lang": "en",
                    "replying_to_status": "1900000000000000001",
                    "author": {"name": "Systems Eng", "screen_name": "syseng_dev"},
                },
                {
                    "id": "1900000000000000001",
                    "text": "1/ v2.4 cuts cold starts by 35% vs quoted v2.3 chart.",
                    "created_at": "Wed Mar 18 05:20:00 +0000 2026",
                    "lang": "en",
                    "replies": 42,
                    "author": {"name": "Systems Eng", "screen_name": "syseng_dev"},
                    "media": {"photos": [{"url": "https://pbs.twimg.com/media/post_chart.png", "altText": "v2.4 chart"}]},
                    "quote": {
                        "id": "1899999999999999999",
                        "text": "v2.3 baseline p95 cold start 420ms.",
                        "author": {"name": "Bench Bot", "screen_name": "bench_bot"},
                        "media": {"photos": [{"url": "https://pbs.twimg.com/media/quoted_chart.png"}]},
                    },
                },
            ],
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            raw_path = tmp / "raw.json"
            out_dir = tmp / "run"
            raw_path.write_text(json.dumps(raw_bundle), encoding="utf-8")

            res = run_cli("x_evidence", str(raw_path), "--out-dir", str(out_dir))
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            ev = json.loads((out_dir / "evidence_thread.json").read_text(encoding="utf-8"))
            self.assertEqual(ev["rootStatusId"], "1900000000000000001")
            self.assertEqual([p["statusId"] for p in ev["posts"]], ["1900000000000000001", "1900000000000000002"])
            self.assertEqual([p["index"] for p in ev["posts"]], [1, 2])
            self.assertEqual(ev["posts"][1]["publishedAt"], "2026-03-18T05:25:00Z")
            self.assertEqual(ev["coverage"]["quotedCount"], 1)
            self.assertEqual(ev["coverage"]["mediaCount"], 2)
            self.assertEqual(ev["links"], ["https://example.com/bench"])

            sources = {(m["source"], m["statusId"], m["url"]) for m in ev["mediaManifest"]}
            self.assertIn(("post", "1900000000000000001", "https://pbs.twimg.com/media/post_chart.png"), sources)
            self.assertIn(("quote", "1899999999999999999", "https://pbs.twimg.com/media/quoted_chart.png"), sources)

        # 인증 쿠키가 포함된 번들은 공개 전용 정책에 따라 거부해야 한다.
        with self.assertRaises(ValueError):
            self.mod.build_thread_evidence({
                "cookies": "auth_token=0123456789abcdef",
                "tweet": {"id": "12345", "text": "private"},
            })

    def test_parses_naive_and_variable_fractional_timestamps(self):
        self.assertEqual(self.mod.parse_timestamp("2026-03-18T14:25:00"), "2026-03-18T14:25:00")
        self.assertEqual(self.mod.parse_timestamp("2026-03-18T14:25:00.5Z"), "2026-03-18T14:25:00Z")
        self.assertEqual(self.mod.parse_timestamp("2026-03-18T14:25:00.1234567Z"), "2026-03-18T14:25:00Z")

    def test_extracts_x_article_body_and_query_format_media_extension(self):
        article_bundle = {
            "code": 200,
            "tweet": {
                "id": "1900000000000000500",
                "text": "",
                "created_at": "2026-03-20T09:00:00Z",
                "author": {"name": "Research Desk", "screen_name": "res_desk"},
                "article": {
                    "title": "Q1 Liquidity Conditions",
                    "preview_text": "Short preview.",
                    "cover_media": {
                        "media_info": {
                            "original_img_url": "https://pbs.twimg.com/media/article_cover?format=png&name=large"
                        }
                    },
                    "content": {
                        "blocks": [
                            {"type": "header-two", "text": "Key Observations"},
                            {"type": "unstyled", "text": "Overnight repo spreads narrowed by 12 bps."},
                            {"type": "unordered-list-item", "text": "See data at https://example.com/repo-data"},
                        ]
                    },
                },
            },
        }
        ev = self.mod.build_thread_evidence(article_bundle)
        post = ev["posts"][0]
        self.assertIn("Q1 Liquidity Conditions", post["text"])
        self.assertIn("## Key Observations", post["text"])
        self.assertIn("Overnight repo spreads narrowed by 12 bps.", post["text"])
        self.assertEqual(post["article"]["title"], "Q1 Liquidity Conditions")
        self.assertEqual(ev["links"], ["https://example.com/repo-data"])
        self.assertEqual(len(ev["mediaManifest"]), 1)
        self.assertEqual(
            self.mod._infer_media_extension("https://pbs.twimg.com/media/article_cover?format=png&name=large"),
            ".png",
        )
        self.assertEqual(
            self.mod._infer_media_extension("https://pbs.twimg.com/media/img?format=webp"),
            ".webp",
        )


class XVerifyMarkdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("verify_markdown")

    def test_validates_post_indices_status_ids_lists_and_secrets(self):
        known = {"1900000000000000001", "1900000000000000002", "1899999999999999999"}
        good_md = """# X Thread Summary

1. @syseng_dev announces v2.4 (PR [#23], issue [#112]) in [post #1] (x:1900000000000000001), quoting [baseline](https://x.com/bench_bot/status/1899999999999999999).
2. Benchmark scripts are linked in post #2 (x:1900000000000000002).
"""
        ok_report = self.mod.verify_markdown(good_md, post_count=2, known_status_ids=known, expected_count=2)
        self.assertTrue(ok_report["ok"], msg=ok_report)
        self.assertEqual(ok_report["stats"]["postCitations"], 2)

        bad_md = """# Broken Summary

1. Hallucinated post #5 and unknown x:9999999999999999999.
3. Also cites https://x.com/someone/status/8888888888888888888.

```sh
curl -H "Cookie: auth_token=0123456789abcdef0123456789abcdef" https://x.com
```
"""
        bad_report = self.mod.verify_markdown(bad_md, post_count=2, known_status_ids=known, expected_count=2)
        self.assertFalse(bad_report["ok"])
        codes = {issue["code"] for issue in bad_report["issues"]}
        self.assertIn("post-index-exceeds-count", codes)
        self.assertIn("unknown-status-id", codes)
        self.assertIn("list-index-gap", codes)
        self.assertIn("expected-count-mismatch", codes)
        self.assertIn("secret-detected", codes)


if __name__ == "__main__":
    unittest.main()
