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
            self.assertEqual(bundle["accessTier"], "public")
            self.assertTrue(bundle["publishable"])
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

    def test_http_401_blocks_by_default_and_rejects_cookie_env_without_opt_in(self):
        err_401 = self.mod.BlockedXError("HTTP 401 blocked", status_id="777", http_status=401, code="http-401")
        with patch.object(self.mod, "fetch_single_public_post", side_effect=err_401), patch.object(
            self.mod, "fetch_via_local_session"
        ) as mock_local:
            with self.assertRaises(self.mod.BlockedXError) as ctx:
                self.mod.fetch_public_thread("https://x.com/locked_user/status/777")
            self.assertEqual(ctx.exception.http_status, 401)
            mock_local.assert_not_called()

        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / "x.env"
            env_file.write_text("TWITTER_AUTH_TOKEN=tok\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.mod.fetch_public_thread(
                    "https://x.com/locked_user/status/777",
                    allow_local_session=False,
                    cookie_env_path=env_file,
                )
            res = run_cli("fetch_public_x", "https://x.com/locked_user/status/777", "--cookie-env", str(env_file))
            self.assertEqual(res.returncode, 2)
            self.assertIn("--allow-local-session", res.stderr)

    def test_allow_local_session_falls_back_only_on_http_401_and_never_leaks_secrets(self):
        err_401 = self.mod.BlockedXError("HTTP 401 blocked", status_id="501", http_status=401, code="http-401")
        secret_auth = "super_secret_auth_token_987654321"
        secret_ct0 = "super_secret_ct0_value_123456789"
        twitter_cli_payload = {
            "ok": True,
            "data": [
                {
                    "id": "501",
                    "text": "Protected chart note",
                    "createdAt": "Wed Dec 30 09:00:00 +0000 2026",
                    "lang": "en",
                    "author": {"name": "Locked Author", "screenName": "locked_author"},
                    "media": [{"type": "photo", "url": "https://pbs.twimg.com/media/protected_chart.png"}],
                    "quotedTweet": {
                        "id": "499",
                        "text": "Quoted chart baseline",
                        "author": {"name": "Public Desk", "screenName": "public_desk"},
                        "media": [{"type": "photo", "url": "https://pbs.twimg.com/media/quoted_baseline.png"}],
                    },
                    "metrics": {"replies": 1, "retweets": 2, "likes": 3},
                },
                {
                    "id": "502",
                    "text": "Other user reply should be filtered when same_author_only=True",
                    "inReplyToStatusId": "501",
                    "author": {"name": "Other User", "screenName": "other_user"},
                },
            ],
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / "cookie.env"
            env_file.write_text(
                f"export TWITTER_AUTH_TOKEN='{secret_auth}'\n"
                f'TWITTER_CT0="{secret_ct0}"\n'
                "UNRELATED_KEY=ignore_me\n",
                encoding="utf-8",
            )
            captured_env: dict[str, str] = {}

            def fake_run(cmd, *, env, capture_output, text, timeout, check):
                captured_env.update(env)
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(twitter_cli_payload), stderr="")

            with patch.object(self.mod, "fetch_single_public_post", side_effect=err_401), patch.object(
                self.mod.shutil, "which", side_effect=lambda name: "/usr/local/bin/twitter" if name == "twitter" else None
            ), patch.object(self.mod.subprocess, "run", side_effect=fake_run):
                bundle = self.mod.fetch_public_thread(
                    "https://x.com/locked_author/status/501",
                    same_author_only=True,
                    allow_local_session=True,
                    cookie_env_path=env_file,
                )

            self.assertEqual(captured_env.get("TWITTER_AUTH_TOKEN"), secret_auth)
            self.assertEqual(captured_env.get("TWITTER_CT0"), secret_ct0)
            self.assertNotIn("UNRELATED_KEY", captured_env)
            self.assertEqual(bundle["accessTier"], "protected_local_only")
            self.assertFalse(bundle["publishable"])
            self.assertEqual(bundle["providers"], ["twitter_cli_local_session"])
            self.assertEqual([p["id"] for p in bundle["posts"]], ["501"])
            self.assertEqual(bundle["posts"][0]["quote"]["id"], "499")
            dumped = json.dumps(bundle)
            self.assertNotIn(secret_auth, dumped)
            self.assertNotIn(secret_ct0, dumped)

        # HTTP 403/404/429/451은 --allow-local-session을 켜도 폴백하지 않고 차단한다.
        for status_code in (403, 404, 429, 451):
            with self.subTest(http_status=status_code):
                err = self.mod.BlockedXError(
                    f"HTTP {status_code} blocked",
                    status_id="888",
                    http_status=status_code,
                    code=f"http-{status_code}",
                )
                with patch.object(self.mod, "fetch_single_public_post", side_effect=err), patch.object(
                    self.mod, "fetch_via_local_session"
                ) as mock_local:
                    with self.assertRaises(self.mod.BlockedXError) as ctx:
                        self.mod.fetch_public_thread(
                            "https://x.com/someone/status/888",
                            allow_local_session=True,
                        )
                    self.assertEqual(ctx.exception.http_status, status_code)
                    mock_local.assert_not_called()

    def test_local_session_redacts_secrets_on_failure_and_handles_timeout(self):
        secret_auth = "secret_auth_leak_test_abc123"
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / "cookie.env"
            env_file.write_text(f"TWITTER_AUTH_TOKEN={secret_auth}\n", encoding="utf-8")

            failed_proc = subprocess.CompletedProcess(
                ["twitter"], 1, stdout="", stderr=f"Auth failed with token {secret_auth}"
            )
            with patch.object(
                self.mod.shutil, "which", side_effect=lambda name: "/usr/local/bin/twitter" if name == "twitter" else None
            ), patch.object(self.mod.subprocess, "run", return_value=failed_proc):
                with self.assertRaises(self.mod.BlockedXError) as ctx:
                    self.mod.fetch_via_local_session("501", cookie_env_path=env_file)
                self.assertEqual(ctx.exception.code, "local-session-failed")
                self.assertNotIn(secret_auth, ctx.exception.reason)
                self.assertIn("[REDACTED]", ctx.exception.reason)

            with patch.object(
                self.mod.shutil, "which", side_effect=lambda name: "/usr/local/bin/twitter" if name == "twitter" else None
            ), patch.object(
                self.mod.subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd=["twitter"], timeout=30)
            ):
                with self.assertRaises(self.mod.BlockedXError) as ctx:
                    self.mod.fetch_via_local_session("501", cookie_env_path=env_file)
                self.assertEqual(ctx.exception.code, "local-session-timeout")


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
            self.assertEqual(ev["access"], {"accessTier": "public", "publishable": True})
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

    def test_propagates_protected_local_only_access_tier_across_single_and_merged_inputs(self):
        public_bundle = {
            "accessTier": "public",
            "publishable": True,
            "providers": ["fxtwitter"],
            "posts": [
                {
                    "id": "600",
                    "text": "Public starter post",
                    "created_at": "2026-12-30T08:00:00Z",
                    "author": {"name": "Public User", "screen_name": "pub_user"},
                }
            ],
        }
        protected_bundle = {
            "source": "local_session_x_fetch",
            "accessTier": "protected_local_only",
            "publishable": False,
            "providers": ["twitter_cli_local_session"],
            "posts": [
                {
                    "id": "601",
                    "text": "Protected reply with chart",
                    "created_at": "2026-12-30T09:00:00Z",
                    "replying_to_status": "600",
                    "author": {"name": "Locked User", "screen_name": "locked_user"},
                    "media": {"photos": [{"url": "https://pbs.twimg.com/media/local_only.png"}]},
                    "quote": {
                        "id": "599",
                        "text": "Quoted chart",
                        "author": {"name": "Chart Desk", "screen_name": "chart_desk"},
                        "media": {"photos": [{"url": "https://pbs.twimg.com/media/quoted_local.png"}]},
                    },
                }
            ],
        }

        ev_single = self.mod.build_thread_evidence(protected_bundle)
        self.assertEqual(ev_single["access"], {"accessTier": "protected_local_only", "publishable": False})
        self.assertEqual(ev_single["coverage"]["mediaCount"], 2)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pub_path = tmp / "public.json"
            prot_path = tmp / "protected.json"
            out_dir = tmp / "merged"
            pub_path.write_text(json.dumps(public_bundle), encoding="utf-8")
            prot_path.write_text(json.dumps(protected_bundle), encoding="utf-8")

            res = run_cli("x_evidence", str(pub_path), str(prot_path), "--out-dir", str(out_dir))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            summary = json.loads(res.stdout)
            self.assertEqual(summary["accessTier"], "protected_local_only")
            self.assertFalse(summary["publishable"])

            merged = json.loads((out_dir / "evidence_thread.json").read_text(encoding="utf-8"))
            self.assertEqual(merged["access"], {"accessTier": "protected_local_only", "publishable": False})
            self.assertEqual([p["statusId"] for p in merged["posts"]], ["600", "601"])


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
