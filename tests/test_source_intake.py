import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "plugins/source-intake/skills/source-intake/scripts"
VIDEO_ANALYSIS_EXAMPLE = ROOT / "plugins/video-analysis/skills/video-analysis/references/analysis.json"
SOURCE_ITEM_EXAMPLE = ROOT / "plugins/source-intake/skills/source-intake/references/source_item.json"


def load_script(name: str):
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"source_intake_{name}", path)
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


class DiscoverFeedsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("discover_feeds")

    def test_parses_rss_atom_and_youtube_feeds_and_filters_since(self):
        rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>Research Digest</title>
    <link>https://example.com/blog</link>
    <item>
      <title>Older Macro Note</title>
      <link>https://example.com/blog/older?utm_source=rss</link>
      <pubDate>Tue, 10 Feb 2026 08:00:00 GMT</pubDate>
      <dc:creator>Jane Doe</dc:creator>
      <description>Summary of February note.</description>
    </item>
    <item>
      <title>March Systems Report</title>
      <link>https://example.com/blog/march-report?utm_medium=feed#top</link>
      <pubDate>Wed, 18 Mar 2026 09:30:00 GMT</pubDate>
      <dc:creator>Jane Doe</dc:creator>
      <description>Summary of March report.</description>
    </item>
  </channel>
</rss>
"""
        atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Engineering Notes</title>
  <link rel="alternate" href="https://eng.example.org/"/>
  <entry>
    <title>Compiler Pipeline Update</title>
    <link rel="alternate" href="https://eng.example.org/posts/compiler-update/"/>
    <published>2026-03-15T12:00:00Z</published>
    <author><name>Alex Kim</name></author>
    <summary>Details on pipeline latency.</summary>
  </entry>
</feed>
"""
        yt_atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
  <title>Demo Channel</title>
  <entry>
    <id>yt:video:dQw4w9WgXcQ</id>
    <yt:videoId>dQw4w9WgXcQ</yt:videoId>
    <title>March Architecture Review</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"/>
    <author><name>Demo Channel</name></author>
    <published>2026-03-20T05:00:00+00:00</published>
    <media:group>
      <media:description>Walkthrough of the new architecture.</media:description>
    </media:group>
  </entry>
  <entry>
    <id>yt:video:oldVideo1234</id>
    <yt:videoId>oldVideo1234</yt:videoId>
    <title>January Kickoff</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=oldVideo1234"/>
    <author><name>Demo Channel</name></author>
    <published>2026-01-05T05:00:00+00:00</published>
  </entry>
</feed>
"""
        rss_parsed = self.mod.parse_feed_xml(rss_xml, feed_url="https://example.com/rss.xml")
        atom_parsed = self.mod.parse_feed_xml(atom_xml, feed_url="https://eng.example.org/atom.xml")
        yt_parsed = self.mod.parse_feed_xml(
            yt_atom_xml,
            feed_url="https://www.youtube.com/feeds/videos.xml?channel_id=UC_test",
        )

        self.assertEqual(rss_parsed["feedType"], "rss")
        self.assertEqual(atom_parsed["feedType"], "atom")
        self.assertEqual(yt_parsed["feedType"], "youtube_atom")

        combined = rss_parsed["items"] + atom_parsed["items"] + yt_parsed["items"]
        filtered = self.mod.filter_entries(combined, since="2026-03-15")
        self.assertEqual(len(filtered), 3)
        self.assertEqual([item["sourceKey"] for item in filtered], [
            "yt:dQw4w9WgXcQ",
            filtered[1]["sourceKey"],
            filtered[2]["sourceKey"],
        ])
        self.assertEqual(filtered[0]["sourceType"], "youtube")
        self.assertEqual(filtered[0]["videoId"], "dQw4w9WgXcQ")
        self.assertEqual(filtered[0]["summary"], "Walkthrough of the new architecture.")

        march_rss = next(item for item in filtered if item["title"] == "March Systems Report")
        self.assertEqual(march_rss["canonicalUrl"], "https://example.com/blog/march-report")
        self.assertTrue(march_rss["sourceKey"].startswith("web:"))

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            rss_file = root / "rss.xml"
            yt_file = root / "yt.xml"
            rss_file.write_text(rss_xml, encoding="utf-8")
            yt_file.write_text(yt_atom_xml, encoding="utf-8")

            res = run_cli("discover_feeds", str(rss_file), str(yt_file), "--since", "2026-03-16")
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            report = json.loads(res.stdout)
            self.assertEqual(report["count"], 2)
            self.assertEqual(report["errors"], [])
            self.assertEqual({item["title"] for item in report["items"]}, {
                "March Systems Report",
                "March Architecture Review",
            })

    def test_rejects_non_http_schemes(self):
        for bad_source in ("file:///etc/passwd", "ftp://example.com/feed.xml", "data:text/xml,<rss/>"):
            with self.subTest(source=bad_source):
                with self.assertRaises(ValueError):
                    self.mod.load_feed_source(bad_source)
                report = self.mod.discover_feeds([bad_source])
                self.assertEqual(report["count"], 0)
                self.assertEqual(len(report["errors"]), 1)
                self.assertIn("Unsupported feed URL scheme", report["errors"][0]["error"])


class DateParsingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.common = load_script("_common")

    def test_parses_naive_compact_offset_and_variable_fractional_iso_dates(self):
        self.assertEqual(self.common.parse_any_date("2026-03-12T08:30:00"), "2026-03-12T08:30:00")
        self.assertEqual(self.common.parse_any_date("2026-03-12 08:30:00.5"), "2026-03-12T08:30:00")
        self.assertEqual(self.common.parse_any_date("2026-03-12T08:30:00+0900"), "2026-03-11T23:30:00Z")
        self.assertEqual(self.common.parse_any_date("2026-03-12T08:30:00.5Z"), "2026-03-12T08:30:00Z")
        self.assertEqual(self.common.parse_any_date("2026-03-12T08:30:00.1234567Z"), "2026-03-12T08:30:00Z")

        self.assertTrue(self.common.is_valid_iso_date_or_datetime("2026-03-12T08:30:00"))
        self.assertTrue(self.common.is_valid_iso_date_or_datetime("2026-03-12T08:30:00+0900"))
        self.assertTrue(self.common.is_valid_iso_date_or_datetime("2026-03-12T08:30:00.5Z"))
        self.assertFalse(self.common.is_valid_utc_iso_datetime("2026-03-12T08:30:00"))
        self.assertTrue(self.common.is_valid_utc_iso_datetime("2026-03-12T08:30:00.5Z"))


class FetchWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("fetch_web")
        cls.validator = load_script("validate_source_item")

    def test_extracts_metadata_body_images_links_and_passes_validation(self):
        html = """<!doctype html>
<html lang="en-US">
<head>
  <meta charset="utf-8">
  <title>Quarterly Latency Review - Example Lab</title>
  <link rel="canonical" href="https://example.com/posts/q1-latency?utm_source=newsletter">
  <meta property="og:title" content="Quarterly Latency Review">
  <meta property="og:site_name" content="Example Lab">
  <meta name="description" content="Benchmark measurements for p99 request latency across three regions.">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Article",
    "headline": "Quarterly Latency Review",
    "author": {"@type": "Person", "name": "Minji Park"},
    "datePublished": "2026-03-12T08:30:00Z",
    "publisher": {"@type": "Organization", "name": "Example Lab"}
  }
  </script>
</head>
<body>
  <nav><a href="/ignored">Navigation Link</a></nav>
  <article>
    <h1>Quarterly Latency Review</h1>
    <p>Median latency stayed at 18ms while p99 latency fell from 142ms to 94ms after queue tuning.</p>
    <h2>Regional Breakdown</h2>
    <p>See the raw benchmark table at <a href="https://benchmarks.example.com/q1">benchmark archive</a>.</p>
    <img src="/images/p99-chart.png" alt="p99 latency trend chart">
    <img data-src="https://cdn.example.com/charts/region-bar.webp" alt="Regional bar chart">
  </article>
  <footer><p>Copyright Example Lab</p></footer>
</body>
</html>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            html_file = tmp / "article.html"
            out_dir = tmp / "bundle"
            html_file.write_text(html, encoding="utf-8")

            res = run_cli(
                "fetch_web",
                "https://example.com/posts/q1-latency?ref=home",
                "--html-file",
                str(html_file),
                "--feed-url",
                "https://example.com/feed.xml",
                "--out-dir",
                str(out_dir),
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)

            item = json.loads((out_dir / "source_item.json").read_text(encoding="utf-8"))
            content = (out_dir / "content.md").read_text(encoding="utf-8")

            self.assertEqual(item["sourceType"], "web_article")
            self.assertTrue(item["sourceKey"].startswith("web:"))
            self.assertEqual(item["canonicalUrl"], "https://example.com/posts/q1-latency")
            self.assertEqual(item["title"], "Quarterly Latency Review")
            self.assertEqual(item["author"], "Minji Park")
            self.assertEqual(item["channelOrPublisher"], "Example Lab")
            self.assertEqual(item["publishedAt"], "2026-03-12T08:30:00Z")
            self.assertEqual(item["language"], "en")
            self.assertIn("https://benchmarks.example.com/q1", item["links"])
            self.assertEqual(item["sourceMeta"]["web"]["feedUrl"], "https://example.com/feed.xml")
            self.assertEqual(item["sourceMeta"]["web"]["imageUrls"], [
                "https://example.com/images/p99-chart.png",
                "https://cdn.example.com/charts/region-bar.webp",
            ])
            self.assertIn("Median latency stayed at 18ms", content)
            self.assertNotIn("Navigation Link", content)
            self.assertNotIn("Copyright Example Lab", content)
            self.assertTrue(item["unverified"])

            report = self.validator.validate_source_item_file(out_dir / "source_item.json")
            self.assertTrue(report["ok"], msg=report)

    def test_detects_paywall_and_captcha_without_bypass(self):
        challenge_html = """<html><head><title>Just a moment...</title></head>
<body><div class="cf-challenge">Verify you are human</div></body></html>"""
        with self.assertRaises(self.mod.BlockedSourceError) as ctx:
            self.mod.extract_web_html(challenge_html, "https://example.com/gated")
        self.assertEqual(ctx.exception.code, "captcha-or-bot-challenge")

        paywall_html = """<html><head>
<script type="application/ld+json">{"@type": "NewsArticle", "isAccessibleForFree": false}</script>
</head><body><article><p>Preview paragraph only.</p></article></body></html>"""
        with tempfile.TemporaryDirectory() as tmpdir:
            html_file = Path(tmpdir) / "paywall.html"
            html_file.write_text(paywall_html, encoding="utf-8")
            res = run_cli("fetch_web", "https://example.com/paid", "--html-file", str(html_file))
            self.assertEqual(res.returncode, 1)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["status"], "blocked")
            self.assertEqual(payload["code"], "paywall-detected")

    def test_heading_links_and_duplicate_rel_author_parse_cleanly(self):
        html = """<!doctype html>
<html lang="ko">
<head><title>블로그 글</title></head>
<body>
  <article>
    <p>By <a rel="author" href="/authors/alice">Alice Kim</a></p>
    <h1><a href="https://example.com/posts/main">Main Headline</a></h1>
    <h2><a href="https://example.com/posts/sec-1">First Section</a></h2>
    <p>This paragraph explains the first benchmark result in detail for the quarterly review.</p>
    <a href="https://example.com/posts/sec-2"><h3>Second Section</h3></a>
    <p>This paragraph explains the second benchmark result with sufficient body text.</p>
    <p>Author bio: <a rel="author" href="/authors/alice">Alice Kim</a></p>
  </article>
</body>
</html>
"""
        item, content_md = self.mod.extract_web_html(html, "https://example.com/posts/main")
        self.assertEqual(item["author"], "Alice Kim")
        self.assertIn("# Main Headline\n", content_md)
        self.assertIn("## First Section\n", content_md)
        self.assertIn("### Second Section\n", content_md)
        self.assertNotIn("First Sectionhttps://", content_md)
        self.assertNotIn("Second Sectionhttps://", content_md)
        self.assertIn("https://example.com/posts/sec-1", item["links"])
        self.assertIn("https://example.com/posts/sec-2", item["links"])


class WrapVideoAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("wrap_video_analysis")
        cls.validator = load_script("validate_source_item")

    def test_wraps_video_analysis_fixture_losslessly(self):
        analysis = json.loads(VIDEO_ANALYSIS_EXAMPLE.read_text(encoding="utf-8"))
        metadata = {
            "id": "example",
            "title": "Title Persistence Demo",
            "uploader": "QA Channel",
            "channel": "QA Channel",
            "upload_date": "20260314",
            "duration": 14,
            "language": "en",
            "webpage_url": "https://www.youtube.com/watch?v=example&t=5s",
            "description": "Spec docs: https://docs.example.com/title-persistence",
        }
        summary_md = "# Title Persistence Demo\n\n- [00:10-00:14] Refresh confirms edited title persists.\n"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            run_dir = tmp / "run"
            out_dir = tmp / "out"
            run_dir.mkdir()
            (run_dir / "analysis.json").write_text(json.dumps(analysis), encoding="utf-8")
            (run_dir / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
            (run_dir / "summary.md").write_text(summary_md, encoding="utf-8")

            res = run_cli("wrap_video_analysis", str(run_dir), "--out-dir", str(out_dir))
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            item = json.loads((out_dir / "source_item.json").read_text(encoding="utf-8"))
            self.assertEqual(item["schemaVersion"], "1.0")
            self.assertEqual(item["sourceKey"], "yt:example")
            self.assertEqual(item["sourceType"], "youtube")
            self.assertEqual(item["canonicalUrl"], "https://www.youtube.com/watch?v=example")
            self.assertEqual(item["publishedAt"], "2026-03-14")
            self.assertEqual(item["links"], ["https://docs.example.com/title-persistence"])

            # video-analysis 핵심 필드의 무손실 매핑 검증
            video_meta = item["sourceMeta"]["video"]
            self.assertEqual(video_meta["videoId"], analysis["videoId"])
            self.assertEqual(video_meta["timelineFingerprint"], analysis["timelineFingerprint"])
            self.assertEqual(video_meta["coverage"], analysis["coverage"])
            self.assertEqual(video_meta["durationSeconds"], 14)

            self.assertEqual(len(item["sections"]), len(analysis["sections"]))
            self.assertEqual(item["sections"][0]["location"], "[00:10-00:14]")
            self.assertEqual(item["sections"][0]["summary"], analysis["sections"][0]["summary"])
            self.assertEqual(item["sections"][0]["evidence"], analysis["sections"][0]["evidence"])

            self.assertEqual(len(item["visualEvidence"]), len(analysis["visualChecks"]))
            self.assertEqual(item["visualEvidence"][0]["location"], "[00:14]")
            self.assertEqual(item["visualEvidence"][0]["question"], analysis["visualChecks"][0]["question"])
            self.assertEqual(item["visualEvidence"][0]["observation"], analysis["visualChecks"][0]["observation"])
            self.assertEqual(item["visualEvidence"][0]["unresolved"], analysis["visualChecks"][0]["unresolved"])
            self.assertEqual(item["visualEvidence"][0]["evidence"], analysis["visualChecks"][0]["evidence"])

            self.assertEqual(len(item["claims"]), len(analysis["findings"]))
            self.assertEqual(item["claims"][0]["text"], analysis["findings"][0]["conclusion"])
            self.assertEqual(item["claims"][0]["location"], "[00:14]")
            self.assertEqual(item["claims"][0]["evidence"], analysis["findings"][0]["evidence"])

            # whisper: missing 트랙이 unverified[]로 전파되었는지 확인
            self.assertTrue(any("whisper" in entry for entry in item["unverified"]))

            # purpose는 질문 프롬프트이므로 사실 요약(sections/claims)이 있으면 summary를 오염시키지 않는다.
            self.assertEqual(video_meta["purpose"], analysis["purpose"])
            self.assertNotIn(analysis["purpose"], item["summary"])
            self.assertIn("refresh", item["summary"])

            report = self.validator.validate_source_item_file(out_dir / "source_item.json")
            self.assertTrue(report["ok"], msg=report)


class ExtractPdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("extract_pdf")
        cls.validator = load_script("validate_source_item")

    def test_builds_pdf_intake_with_pages_and_fallback_mode(self):
        fake_pdf_bytes = b"%PDF-1.4\n%fake-pdf-payload\n"
        item, content_md, fallback = self.mod.build_pdf_intake(
            file_name="q1-report.pdf",
            file_bytes=fake_pdf_bytes,
            pages=[
                "Executive Overview. Reference: https://example.com/data-sheet",
                "",
            ],
            pdf_metadata={"title": "Q1 Operations Report", "author": "Ops Team", "publishedAt": "D:20260301100000Z"},
            extractor="pypdf",
        )
        self.assertFalse(fallback)
        self.assertTrue(item["sourceKey"].startswith("pdf:"))
        self.assertIsNone(item["canonicalUrl"])
        self.assertEqual(item["publishedAt"], "2026-03-01T10:00:00Z")
        self.assertEqual(item["sourceMeta"]["pdf"]["pageCount"], 2)
        self.assertEqual(item["sections"][0]["location"], "p.1")
        self.assertIn("## [p.1]", content_md)
        self.assertIn("https://example.com/data-sheet", item["links"])
        self.assertTrue(any("p.2" in u for u in item["unverified"]))

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pdf_file = tmp / "sample.pdf"
            out_dir = tmp / "out"
            pdf_file.write_bytes(fake_pdf_bytes)

            res = run_cli("extract_pdf", str(pdf_file), "--force-fallback", "--out-dir", str(out_dir))
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["fallbackRequired"])
            self.assertTrue(payload["guidance"])

            report = self.validator.validate_source_item_file(out_dir / "source_item.json")
            self.assertTrue(report["ok"], msg=report)


class WrapXBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("wrap_x_bundle")
        cls.validator = load_script("validate_source_item")

    def test_wraps_fxtwitter_and_thread_bundles_and_rejects_cookies(self):
        fxtwitter_payload = {
            "code": 200,
            "tweet": {
                "id": "1900000000000000001",
                "text": "Release 2.4 cuts cold starts by 35%. Benchmarks: https://example.com/release-2-4",
                "created_at": "Wed Mar 18 14:20:00 +0000 2026",
                "lang": "en",
                "replies": 42,
                "author": {"name": "Systems Eng", "screen_name": "syseng_dev"},
                "quote": {
                    "id": "1899999999999999999",
                    "text": "Baseline measurements from 2.3.",
                    "author": {"screen_name": "bench_bot"},
                    "media": {
                        "photos": [
                            {"url": "https://pbs.twimg.com/media/quoted_chart.png"}
                        ]
                    },
                },
                "media": {
                    "photos": [
                        {"url": "https://pbs.twimg.com/media/chart1.png"}
                    ]
                },
            },
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            bundle_path = tmp / "fxtwitter.json"
            out_dir = tmp / "out"
            bundle_path.write_text(json.dumps(fxtwitter_payload), encoding="utf-8")

            res = run_cli("wrap_x_bundle", str(bundle_path), "--out-dir", str(out_dir))
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            item = json.loads((out_dir / "source_item.json").read_text(encoding="utf-8"))
            self.assertEqual(item["sourceKey"], "x:1900000000000000001")
            self.assertEqual(item["sourceType"], "x_thread")
            self.assertEqual(item["canonicalUrl"], "https://x.com/syseng_dev/status/1900000000000000001")
            self.assertEqual(item["publishedAt"], "2026-03-18T14:20:00Z")
            self.assertEqual(item["sourceMeta"]["x"]["statusId"], "1900000000000000001")
            self.assertEqual(item["sourceMeta"]["x"]["authorHandle"], "syseng_dev")
            self.assertEqual(item["sourceMeta"]["x"]["quotedIds"], ["1899999999999999999"])
            self.assertEqual(item["sourceMeta"]["x"]["replyCount"], 42)
            self.assertIn("https://example.com/release-2-4", item["links"])
            self.assertIn("https://pbs.twimg.com/media/chart1.png", item["sourceMeta"]["x"]["mediaUrls"])
            self.assertIn("https://pbs.twimg.com/media/quoted_chart.png", item["sourceMeta"]["x"]["mediaUrls"])
            self.assertTrue(any("chart1.png" in entry for entry in item["unverified"]))
            self.assertTrue(any("quoted_chart.png" in entry for entry in item["unverified"]))

            report = self.validator.validate_source_item_file(out_dir / "source_item.json")
            self.assertTrue(report["ok"], msg=report)

        # 쿠키·인증 토큰 필드가 포함된 입력은 거부해야 한다.
        with self.assertRaises(ValueError):
            self.mod.wrap_x_bundle({
                "cookies": "auth_token=abcdef1234567890",
                "tweet": {"id": "123", "text": "private"},
            })


class ValidateSourceItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.common = load_script("_common")
        cls.validator = load_script("validate_source_item")

    def _write_valid_bundle(self, directory: Path) -> tuple[Path, dict]:
        sample = json.loads(SOURCE_ITEM_EXAMPLE.read_text(encoding="utf-8"))
        content_md = "# Quarterly Architecture Walkthrough\n\nObserved title edit persistence at [00:14].\n"
        item_path, _ = self.common.write_intake_bundle(directory, sample, content_md)
        return item_path, json.loads(item_path.read_text(encoding="utf-8"))

    def test_valid_bundle_passes_and_invalid_cases_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            item_path, base = self._write_valid_bundle(root / "valid")

            res = run_cli("validate_source_item", str(item_path), "--json")
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["ok"])

            # 1. 필수 필드 누락
            missing_dir = root / "missing"
            missing_path, missing_data = self._write_valid_bundle(missing_dir)
            del missing_data["summary"]
            missing_path.write_text(json.dumps(missing_data), encoding="utf-8")
            missing_report = self.validator.validate_source_item_file(missing_path)
            self.assertFalse(missing_report["ok"])
            self.assertIn("missing-field", {i["code"] for i in missing_report["issues"]})

            # 2. sourceKey 접두사 불일치
            prefix_dir = root / "prefix"
            prefix_path, prefix_data = self._write_valid_bundle(prefix_dir)
            prefix_data["sourceKey"] = "web:0123456789abcdef"
            prefix_path.write_text(json.dumps(prefix_data), encoding="utf-8")
            prefix_report = self.validator.validate_source_item_file(prefix_path)
            self.assertFalse(prefix_report["ok"])
            self.assertIn("invalid-source-key-prefix", {i["code"] for i in prefix_report["issues"]})

            # 3. payloadSha256 해시 불일치
            hash_dir = root / "hash"
            hash_path, _ = self._write_valid_bundle(hash_dir)
            (hash_dir / "content.md").write_text("# Tampered body\n", encoding="utf-8")
            hash_report = self.validator.validate_source_item_file(hash_path)
            self.assertFalse(hash_report["ok"])
            self.assertIn("hash-mismatch", {i["code"] for i in hash_report["issues"]})

            # 4. 동반 content.md 누락
            no_content_dir = root / "no-content"
            no_content_path, _ = self._write_valid_bundle(no_content_dir)
            (no_content_dir / "content.md").unlink()
            no_content_report = self.validator.validate_source_item_file(no_content_path)
            self.assertFalse(no_content_report["ok"])
            self.assertIn("missing-content-file", {i["code"] for i in no_content_report["issues"]})

            # 5. 잘못된 ISO-8601 날짜와 비-UTC fetchedAt
            date_dir = root / "bad-date"
            date_path, date_data = self._write_valid_bundle(date_dir)
            date_data["publishedAt"] = "03/15/2026"
            date_data["fetchedAt"] = "2026-03-16T10:20:00+09:00"
            date_path.write_text(json.dumps(date_data), encoding="utf-8")
            date_report = self.validator.validate_source_item_file(date_path)
            self.assertFalse(date_report["ok"])
            codes = {i["code"] for i in date_report["issues"]}
            self.assertIn("invalid-published-at", codes)
            self.assertIn("invalid-fetched-at", codes)

            # 6. content.md 내 시크릿/토큰 혼입 차단
            secret_dir = root / "secret"
            secret_md = "# Leak\n\nauth_token=0123456789abcdef0123456789abcdef\n"
            secret_path, _ = self.common.write_intake_bundle(secret_dir, base, secret_md)
            secret_report = self.validator.validate_source_item_file(secret_path)
            self.assertFalse(secret_report["ok"])
            self.assertIn("secret-detected", {i["code"] for i in secret_report["issues"]})

            # 7. 스키마 미정의 루트 키 거부 (additionalProperties: false)
            extra_dir = root / "extra-key"
            extra_path, extra_data = self._write_valid_bundle(extra_dir)
            extra_data["source_key"] = "typo"
            extra_path.write_text(json.dumps(extra_data), encoding="utf-8")
            extra_report = self.validator.validate_source_item_file(extra_path)
            self.assertFalse(extra_report["ok"])
            self.assertIn("unexpected-field", {i["code"] for i in extra_report["issues"]})

            # 8. 빈(0바이트·공백) content.md 거부
            empty_dir = root / "empty-content"
            empty_path, _ = self.common.write_intake_bundle(empty_dir, base, "   \n")
            empty_report = self.validator.validate_source_item_file(empty_path)
            self.assertFalse(empty_report["ok"])
            self.assertIn("empty-content-file", {i["code"] for i in empty_report["issues"]})

            # 9. 기술 블로그 문서 예제 플레이스홀더는 오탐하지 않는다.
            placeholder_dir = root / "placeholder"
            placeholder_md = '# Guide\n\n```python\napi_key = "your_api_key_here"\n```\n'
            placeholder_path, _ = self.common.write_intake_bundle(placeholder_dir, base, placeholder_md)
            placeholder_report = self.validator.validate_source_item_file(placeholder_path)
            self.assertTrue(placeholder_report["ok"], msg=placeholder_report)


if __name__ == "__main__":
    unittest.main()
