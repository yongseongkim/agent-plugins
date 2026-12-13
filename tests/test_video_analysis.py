import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/video-analysis/skills/video-analysis/scripts"
sys.path.insert(0, str(SCRIPTS))

from inspect_frames import extract
from transcribe import prepare_transcript, sanitize_json_numbers
from video_evidence import build_timeline, compact_ocr_events, write_json


class GeneralVideoAnalysisTests(unittest.TestCase):
    def test_ocr_keeps_per_line_positions_across_frames_and_text_without_positions(self):
        subtitle = {"x": 0.2, "y": 0.88, "width": 0.6, "height": 0.04}
        sign = {"x": 0.1, "y": 0.25, "width": 0.2, "height": 0.08}
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            frames = [
                {"time": 12, "lines": [{"text": "점심 먹으러 가요", **subtitle}, {"text": "서점", **sign}]},
                {"time": 15, "lines": [{"text": "길을 건너면", **subtitle}, {"text": "출구"}]},
            ]
            (run / "ocr.jsonl").write_text("\n".join(json.dumps(frame) for frame in frames))
            events = build_timeline(run, "demo")["events"]
            self.assertEqual([(e["startSeconds"], e["text"], e.get("boundingBox")) for e in events], [
                (12, "점심 먹으러 가요", subtitle), (12, "서점", sign),
                (15, "길을 건너면", subtitle), (15, "출구", None),
            ])
            (run / "onscreen_text.json").write_text(json.dumps({"segments": [
                {"start": 1, "text": "상단 제목", "boundingBox": {**sign, "y": -7e-7}},
                {"start": 2, "text": "위치 미상", "boundingBox": {**sign, "width": 400}},
                {"start": 3, "text": "오른쪽 끝", "boundingBox": {**sign, "x": 0.8000007}},
                {"start": 4, "text": "프레임 밖", "boundingBox": {**sign, "x": 0.82}},
            ]}))
            events = build_timeline(run, "demo")["events"]
            self.assertEqual(events[0]["boundingBox"], {**sign, "y": 0, "height": 0.079999})
            self.assertEqual(events[1]["text"], "위치 미상")
            self.assertNotIn("boundingBox", events[1])
            self.assertEqual(events[2]["boundingBox"], {**sign, "x": 0.800001, "width": 0.199999})
            self.assertNotIn("boundingBox", events[3])

    def test_vtt_preserves_technical_text_and_removes_only_cue_markup(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            (run / "captions.vtt").write_text(
                "WEBVTT\n\n00:00.000 --> 00:02.000 align:start\n"
                "<v Speaker><c.blue><i>List<String></i></c></v> <00:00:01.000>"
                "a < b && c > d; a <b && c > d; &lt;b&gt; <lang en>ok</lang>\n"
            )
            event, = build_timeline(run, "demo")["events"]
            self.assertEqual(event["text"], "List<String> a < b && c > d; a <b && c > d; <b> ok")

    def test_bad_ocr_input_leaves_other_tracks_and_valid_text_writable(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            (run / "captions.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n")
            track = run / "onscreen_text.json"
            for confidence in ("NaN", "Infinity", "unknown", {}):
                with self.subTest(confidence=confidence):
                    track.write_text(json.dumps({"segments": [{"start": 2, "text": "OK", "confidence": confidence}]}))
                    result = build_timeline(run, "demo")
                    write_json(run / "evidence_timeline.json", result)
                    self.assertEqual([e["text"] for e in result["events"]], ["Hello", "OK"])
                    self.assertNotIn("confidence", result["events"][1])
            for contents in (b'{"segments":[null]}', b'{"segments":{}}', b'\xff'):
                with self.subTest(contents=contents):
                    track.write_bytes(contents)
                    result = build_timeline(run, "demo")
                    self.assertEqual(result["sources"]["ocr"]["status"], "error")
                    self.assertEqual([e["text"] for e in result["events"]], ["Hello"])

    def test_multivideo_fingerprint_identifies_the_selected_video(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            videos = [{"videoId": key, "segments": [{"start": 0, "text": key}]} for key in ("a", "b")]
            (run / "captions.json").write_text(json.dumps({"videos": videos}))
            a, b = (build_timeline(run, key) for key in ("a", "b"))
            self.assertNotEqual(a["events"], b["events"])
            self.assertNotEqual(a["inputFingerprint"], b["inputFingerprint"])
            self.assertEqual(a["inputFingerprint"], build_timeline(run, "a")["inputFingerprint"])

    def test_vtt_word_timed_asr_and_frame_ocr_preserve_sources_and_unknown_time(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            (run / "captions.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nStart\n")
            (run / "asr.json").write_text(json.dumps({"segments": [
                {"start": 0, "end": 1, "text": "Start", "words": []},
                {"text": "undated"},
            ]}))
            (run / "ocr.jsonl").write_text('{"time":0.5,"lines":[{"text":"−1.5%","confidence":0.98}]}\n')
            result = build_timeline(run, "demo")
            self.assertEqual([(e["source"], e["startSeconds"], e["text"]) for e in result["events"]],
                             [("transcript", 0, "Start"), ("ocr", 0.5, "−1.5%")])
            self.assertEqual(result["sources"]["whisper"]["duplicateOf"], "transcript")
            self.assertEqual(result["sources"]["whisper"]["untimedSegmentCount"], 1)
            (run / "ocr.jsonl").write_text('broken\n')
            partial = build_timeline(run, "demo")
            self.assertEqual(partial["sources"]["ocr"]["status"], "error")
            self.assertEqual(len(partial["events"]), 1)

    @unittest.skipUnless(shutil.which("ffmpeg"), "frame inspection requires ffmpeg")
    def test_selected_frames_use_playback_timestamps(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "example.mkv"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=10:d=1",
                            "-c:v", "ffv1", str(media)], check=True)
            manifest = extract(media, [0, 0.31, 0.32, 1], "What changes?", run / "visual")
            frames = json.loads(manifest.read_text())["frames"]
            self.assertEqual([f.get("timeSeconds") for f in frames], [0, 0.4, 0.4, None])
            self.assertEqual(frames[1]["image"], frames[2]["image"])
            self.assertTrue((manifest.parent / frames[1]["image"]).is_file())
            self.assertEqual(frames[-1]["status"], "outside-video-frames")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_seek_matches_original_vfr_timestamps_and_skips_redundant_decodes(self):
        import inspect_frames

        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "offset-vfr.mkv"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=48x32:r=10:d=12",
                            "-vf", "select='not(mod(n,3))+not(mod(n,7))'", "-fps_mode", "vfr",
                            "-output_ts_offset", "7", "-c:v", "ffv1", str(media)], check=True)
            raw = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames",
                                           "-show_entries", "frame=best_effort_timestamp_time", "-of", "json",
                                           str(media)], text=True)
            source_times = [float(f["best_effort_timestamp_time"]) for f in json.loads(raw)["frames"]]
            self.assertEqual(source_times[0], 7)
            playback = [round(t - source_times[0], 6) for t in source_times]
            requests = [0, 9.01, 9.02, 10.5, 12, 13]
            with patch.object(inspect_frames, "extract_group", wraps=inspect_frames.extract_group) as groups:
                manifest = extract(media, requests, "Check scene", run / "visual")
            frames = json.loads(manifest.read_text())["frames"]
            expected = [next((t for t in playback if t >= r), None) for r in requests]
            self.assertEqual([f.get("timeSeconds") for f in frames], expected)
            self.assertEqual(frames[1]["image"], frames[2]["image"])
            self.assertEqual([call.args[1] for call in groups.call_args_list], [[0], requests[1:]])
            with self.assertRaisesRegex(ValueError, "No video frame"):
                extract(media, [20], "Outside", run / "visual")
            self.assertEqual(list((run / "visual").iterdir()), [manifest.parent])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_sparse_vfr_reuses_a_frame_across_distant_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "sparse.mkv"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=1:d=12",
                            "-vf", "select='eq(n,0)+eq(n,10)+eq(n,11)'", "-fps_mode", "vfr",
                            "-c:v", "ffv1", str(media)], check=True)
            manifest = extract(media, [0.1, 7.5, 10.5], "Read the slide", run / "out")
            frames = json.loads(manifest.read_text())["frames"]
            self.assertEqual([f["timeSeconds"] for f in frames], [10, 10, 11])
            self.assertEqual(frames[0]["image"], frames[1]["image"])
            self.assertEqual(len(list(manifest.parent.glob("*.jpg"))), 2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_transport_stream_keeps_frames_between_keyframes(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "recording.ts"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=48x32:r=10:d=8",
                            "-c:v", "mpeg2video", "-g", "15", "-f", "mpegts", str(media)], check=True)
            manifest = extract(media, [0, 6.05, 6.06], "Check transport stream", run / "out")
            frames = json.loads(manifest.read_text())["frames"]
            self.assertEqual([f["timeSeconds"] for f in frames], [0, 6.1, 6.1])
            self.assertEqual(frames[1]["image"], frames[2]["image"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_crop_extracts_source_resolution_region_and_rejects_invalid_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "ui.mkv"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x48:r=10:d=1",
                            "-c:v", "ffv1", str(media)], check=True)
            manifest = extract(media, [0.2], "Read button label", run / "visual", crop="0.25,0.5,0.5,0.25")
            report = json.loads(manifest.read_text())
            self.assertEqual(report["crop"], {"x": 0.25, "y": 0.5, "width": 0.5, "height": 0.25})
            image = manifest.parent / report["frames"][0]["image"]
            dims = subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(image),
            ], text=True).strip()
            self.assertEqual(dims, "32x12")
            for bad_crop in ("0.5,0,0.6,0.5", "0,0,0,0.5", "-0.1,0,0.5,0.5", "0.1,0.2"):
                with self.subTest(bad_crop=bad_crop):
                    with self.assertRaises(ValueError):
                        extract(media, [0.2], "Bad crop", run / "visual", crop=bad_crop)

    def test_transcribe_sanitizes_non_finite_floats_before_strict_json_write(self):
        raw = {
            "language": "ko",
            "segments": [
                {
                    "start": 0.0,
                    "end": 2.5,
                    "text": "안녕하세요",
                    "avg_logprob": float("nan"),
                    "compression_ratio": float("inf"),
                    "no_speech_prob": float("-inf"),
                    "words": [{"word": "안녕하세요", "probability": float("nan"), "start": 0.0, "end": 1.0}],
                }
            ],
        }
        prepared = prepare_transcript(raw, "mlx-community/whisper-large-v3-mlx", engine_version="0.4.3")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "asr.json"
            write_json(target, prepared)
            loaded = json.loads(target.read_text(encoding="utf-8"))
        seg = loaded["segments"][0]
        self.assertIsNone(seg["avg_logprob"])
        self.assertIsNone(seg["compression_ratio"])
        self.assertIsNone(seg["no_speech_prob"])
        self.assertIsNone(seg["words"][0]["probability"])
        self.assertEqual(seg["start"], 0.0)
        self.assertEqual(loaded["engine"], "mlx-whisper")
        self.assertEqual(loaded["engine_version"], "0.4.3")
        self.assertEqual(sanitize_json_numbers({"ok": True, "count": 2, "bad": float("nan")}),
                         {"ok": True, "count": 2, "bad": None})

    def test_compact_ocr_events_folds_consecutive_duplicates_without_mutating_inputs(self):
        events = [
            {"source": "whisper", "startSeconds": 0.0, "endSeconds": 1.5, "text": "안녕하세요"},
            {"source": "ocr", "startSeconds": 0.0, "endSeconds": 0.0, "text": "워터마크", "confidence": 0.5},
            {"source": "ocr", "startSeconds": 1.0, "endSeconds": 1.0, "text": "워터마크", "confidence": 0.8},
            {"source": "ocr", "startSeconds": 2.0, "endSeconds": 2.0, "text": "워터마크", "confidence": 0.6},
            {"source": "ocr", "startSeconds": 2.0, "endSeconds": 2.0, "text": "간판 A"},
            {"source": "ocr", "startSeconds": 3.0, "endSeconds": 3.0, "text": "간판 A"},
            {"source": "ocr", "startSeconds": 10.0, "endSeconds": 10.0, "text": "워터마크", "confidence": 0.7},
        ]
        original_end = events[1]["endSeconds"]
        compacted = compact_ocr_events(events)
        self.assertEqual(events[1]["endSeconds"], original_end)
        self.assertEqual(
            [(e["source"], e["startSeconds"], e["endSeconds"], e["text"]) for e in compacted],
            [
                ("whisper", 0.0, 1.5, "안녕하세요"),
                ("ocr", 0.0, 2.0, "워터마크"),
                ("ocr", 2.0, 3.0, "간판 A"),
                ("ocr", 10.0, 10.0, "워터마크"),
            ],
        )
        self.assertEqual(compacted[1]["confidence"], 0.8)


class VerifyMarkdownTests(unittest.TestCase):
    def test_valid_catalog_markdown_passes_links_ranges_duration_and_continuous_lists(self):
        from verify_markdown import verify_markdown

        markdown = """# 3 Camera Moves

Overview mentions `[99:99](https://youtu.be/demo?t=1)` inside inline code, which must be ignored.

```markdown
1. Code block item
9. Skipped inside code fence is ignored
[99:99](https://youtu.be/demo?t=1)
```

## Basic Moves
1. Pan [00:05](https://youtu.be/demo?t=5)
   - Note with sub-list:
     1. Left pan [00:05-00:12](https://www.youtube.com/watch?v=demo&t=5s)
     2. Right pan [00:12](https://youtu.be/demo?t=12)
2. Tilt [01:02](https://www.youtube.com/watch?v=demo&t=1m2s)

## Advanced Moves
3. Dolly [1:01:05](https://youtu.be/demo?t=3665)

## Troubleshooting
1. Re-check exposure at [02:00].
2. Retry render.
"""
        report = verify_markdown(markdown, duration=4000, expected_count=3)
        self.assertTrue(report["ok"], msg=report)
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["stats"]["timestampLinks"], 5)
        self.assertEqual(report["stats"]["standaloneTimestamps"], 1)

    def test_detects_timestamp_arithmetic_duration_range_and_format_errors(self):
        from verify_markdown import verify_markdown

        markdown = """
- Valid start: [00:00](https://youtu.be/demo?t=0)
- Mismatch: [01:30](https://youtu.be/demo?t=100)
- Negative: [00:05](https://youtu.be/demo?t=-5)
- Exceeds duration: [05:00](https://youtu.be/demo?t=300)
- Invalid seconds: [01:65](https://youtu.be/demo?t=125)
- Reversed range: [02:00-01:30](https://youtu.be/demo?t=120)
- Range end exceeds duration: [03:00-04:30](https://youtu.be/demo?t=180)
- Missing time param: [00:45](https://youtu.be/demo)
- Standalone exceeds duration: [04:10]
- Non-timestamp link with oversized t: [jump](https://youtu.be/demo?t=250)
"""
        report = verify_markdown(markdown, duration=200)
        self.assertFalse(report["ok"])
        codes = [issue["code"] for issue in report["issues"]]
        self.assertIn("timestamp-mismatch", codes)
        self.assertIn("negative-timestamp", codes)
        self.assertIn("timestamp-exceeds-duration", codes)
        self.assertIn("invalid-timestamp-format", codes)
        self.assertIn("reversed-timestamp-range", codes)
        self.assertIn("missing-time-param", codes)
        self.assertGreaterEqual(codes.count("timestamp-exceeds-duration"), 4)

    def test_detects_numbered_list_gaps_duplicates_resets_and_expected_count_mismatch(self):
        from verify_markdown import verify_markdown

        markdown = """## Category A
1. First
2. Second
4. Skipped three
4. Duplicate four
1. Unexpected reset without separator

## Category B
6. Resumed with gap after 4
"""
        report = verify_markdown(markdown, expected_count=5)
        self.assertFalse(report["ok"])
        codes = [issue["code"] for issue in report["issues"]]
        self.assertIn("list-index-gap", codes)
        self.assertIn("list-index-duplicate", codes)
        self.assertIn("list-index-order", codes)
        self.assertIn("expected-count-mismatch", codes)

    def test_cli_reads_duration_from_metadata_and_returns_nonzero_on_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            meta = root / "metadata.json"
            meta.write_text(json.dumps({"id": "demo", "duration": 120}), encoding="utf-8")
            good = root / "good.md"
            good.write_text("1. Intro [01:30](https://youtu.be/demo?t=90)\n2. Outro [02:00](https://youtu.be/demo?t=120)\n", encoding="utf-8")
            bad = root / "bad.md"
            bad.write_text("1. Intro [02:10](https://youtu.be/demo?t=130)\n", encoding="utf-8")

            ok_res = subprocess.run(
                [sys.executable, str(SCRIPTS / "verify_markdown.py"), str(good), "--metadata", str(meta), "--expected-count", "2", "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(ok_res.returncode, 0, msg=ok_res.stdout + ok_res.stderr)
            self.assertTrue(json.loads(ok_res.stdout)["ok"])

            bad_res = subprocess.run(
                [sys.executable, str(SCRIPTS / "verify_markdown.py"), str(bad), "--metadata", str(meta), "--json"],
                capture_output=True, text=True,
            )
            self.assertEqual(bad_res.returncode, 1, msg=bad_res.stdout + bad_res.stderr)
            payload = json.loads(bad_res.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["issues"][0]["code"], "timestamp-exceeds-duration")


class ContactSheetTests(unittest.TestCase):
    def test_scene_sample_planning_and_times_file_parsing(self):
        from contact_sheet import parse_times_text, plan_interval_samples, plan_scene_samples

        # 3 clips: [0, 10), [10, 11.2), [11.2, 20)
        # Middle clip is shorter than offset=2.5 so it clamps to its midpoint (10.6).
        self.assertEqual(plan_scene_samples([10.0, 11.2], duration=20.0, offset=2.5), [2.5, 10.6, 13.7])
        self.assertEqual(plan_scene_samples([], duration=1.5, offset=2.5), [0.75])
        self.assertEqual(plan_interval_samples(duration=10.0, interval=3.0), [0.0, 3.0, 6.0, 9.0])

        showinfo_log = (
            "[Parsed_showinfo_1 @ 0x1] n: 0 pts: 2000 pts_time:2.5 duration: 100\n"
            "[Parsed_showinfo_1 @ 0x1] n: 1 pts: 8000 pts_time:10.25 duration: 100\n"
        )
        self.assertEqual(parse_times_text(showinfo_log), [2.5, 10.25])
        self.assertEqual(parse_times_text("# comment\n00:05\n1:02:03\n12.5\n"), [5.0, 3723.0, 12.5])
        self.assertEqual(parse_times_text('{"cuts": [1.5, 4.0]}'), [1.5, 4.0])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_scene_cut_mode_detects_clips_and_renders_tiled_sheets(self):
        from contact_sheet import build_contact_sheets

        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "catalog.mkv"
            # Three distinct 3s color segments -> cuts at ~3s and ~6s, offset by 7s to verify 0-based playback PTS.
            subprocess.run([
                "ffmpeg", "-v", "error",
                "-f", "lavfi", "-i", "color=c=red:s=96x54:r=10:d=3",
                "-f", "lavfi", "-i", "color=c=blue:s=96x54:r=10:d=3",
                "-f", "lavfi", "-i", "color=c=green:s=96x54:r=10:d=3",
                "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0",
                "-output_ts_offset", "7", "-c:v", "ffv1", str(media),
            ], check=True)

            manifest_path = build_contact_sheets(
                media, run / "visual",
                scene_threshold=0.35, offset=1.5, min_gap=0.5,
                cols=2, rows=1, tile_width=160,
            )
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["mode"], "scene")
            self.assertEqual([round(c, 1) for c in manifest["cuts"]], [3.0, 6.0])
            # 3 clips on a 2x1 grid -> 2 sheets (2 cells on sheet 1, 1 cell on sheet 2).
            self.assertEqual(len(manifest["sheets"]), 2)
            self.assertEqual(len(manifest["sheets"][0]["cells"]), 2)
            self.assertEqual(len(manifest["sheets"][1]["cells"]), 1)
            times = [cell["timeSeconds"] for sheet in manifest["sheets"] for cell in sheet["cells"]]
            self.assertEqual([round(t, 1) for t in times], [1.5, 4.5, 7.5])
            for sheet in manifest["sheets"]:
                image = manifest_path.parent / sheet["image"]
                self.assertTrue(image.is_file())
                dims = subprocess.check_output([
                    "ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(image),
                ], text=True).strip()
                self.assertEqual(dims, f"{sheet['width']}x{sheet['height']}")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_cli_at_and_interval_modes_produce_valid_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "clip.mkv"
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=80x60:r=10:d=5",
                "-c:v", "ffv1", str(media),
            ], check=True)

            res = subprocess.run([
                sys.executable, str(SCRIPTS / "contact_sheet.py"), str(media),
                "--at", "0", "00:02", "4.1", "--cols", "3", "--rows", "1",
                "--tile-width", "120", "--out", str(run / "visual"),
            ], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
            manifest_path = Path(res.stdout.strip())
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["mode"], "at")
            self.assertEqual(len(manifest["sheets"]), 1)
            self.assertEqual([round(c["timeSeconds"], 1) for c in manifest["sheets"][0]["cells"]], [0.0, 2.0, 4.1])

            interval_res = subprocess.run([
                sys.executable, str(SCRIPTS / "contact_sheet.py"), str(media),
                "--interval", "2", "--cols", "2", "--rows", "2",
                "--tile-width", "120", "--out", str(run / "visual"),
            ], capture_output=True, text=True)
            self.assertEqual(interval_res.returncode, 0, msg=interval_res.stdout + interval_res.stderr)
            interval_manifest = json.loads(Path(interval_res.stdout.strip()).read_text(encoding="utf-8"))
            self.assertEqual(interval_manifest["mode"], "interval")
            self.assertEqual([round(c["timeSeconds"], 1) for c in interval_manifest["sheets"][0]["cells"]], [0.0, 2.0, 4.0])


