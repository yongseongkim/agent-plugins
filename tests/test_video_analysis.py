import json
import os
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


class LocalVlmTests(unittest.TestCase):
    def test_recommend_model_selects_expected_models_across_memory_tiers_and_families(self):
        from local_vlm import recommend_model, tier_for_memory

        self.assertEqual(tier_for_memory(8), "tiny")
        self.assertEqual(tier_for_memory(16), "fast")
        self.assertEqual(tier_for_memory(24), "balanced")
        self.assertEqual(tier_for_memory(32), "moe-fast")
        self.assertEqual(tier_for_memory(48), "pro")
        self.assertEqual(tier_for_memory(64), "max")
        self.assertEqual(tier_for_memory(128), "max")

        self.assertEqual(recommend_model(memory_gb=8, family="qwen")["id"], "mlx-community/Qwen3.5-2B-MLX-4bit")
        self.assertEqual(recommend_model(memory_gb=8, family="gemma")["id"], "mlx-community/gemma-4-e2b-it-OptiQ-4bit")
        self.assertEqual(recommend_model(memory_gb=16, family="qwen")["id"], "mlx-community/Qwen3.5-4B-MLX-4bit")
        self.assertEqual(recommend_model(memory_gb=16, family="gemma")["id"], "mlx-community/gemma-4-e4b-it-4bit")
        self.assertEqual(recommend_model(memory_gb=24, family="qwen")["id"], "mlx-community/Qwen3.5-9B-MLX-4bit")
        self.assertEqual(recommend_model(memory_gb=24, family="gemma")["id"], "mlx-community/gemma-4-12B-4bit")
        self.assertEqual(recommend_model(memory_gb=32, family="gemma")["id"], "mlx-community/gemma-4-26B-A4B-it-4bit")
        self.assertEqual(recommend_model(memory_gb=48, prefer="fast")["id"], "mlx-community/gemma-4-26B-A4B-it-4bit")
        self.assertEqual(recommend_model(memory_gb=48, family="qwen", prefer="quality")["id"], "mlx-community/Qwen3.5-27B-4bit")
        self.assertEqual(recommend_model(memory_gb=48, family="gemma", prefer="quality")["id"], "mlx-community/gemma-4-31b-it-4bit")
        self.assertEqual(recommend_model(memory_gb=64, family="qwen")["id"], "mlx-community/Qwen4-35B-A3B-4bit")
        self.assertEqual(recommend_model(memory_gb=64, family="gemma")["id"], "mlx-community/gemma-4-31b-it-8bit")

        with self.assertRaises(ValueError):
            recommend_model(memory_gb=0)
        with self.assertRaises(ValueError):
            recommend_model(tier="nonexistent")

    def test_parse_grounding_boxes_normalizes_qwen_xyxy_and_gemma_yxyx_for_inspect_frames(self):
        from inspect_frames import parse_crop
        from local_vlm import infer_coord_order, parse_grounding_boxes

        self.assertEqual(infer_coord_order("mlx-community/Qwen3.5-9B-MLX-4bit"), "xyxy")
        self.assertEqual(infer_coord_order("mlx-community/Qwen4-35B-A3B-4bit"), "xyxy")
        self.assertEqual(infer_coord_order("mlx-community/gemma-4-26B-A4B-it-4bit"), "yxyx")

        qwen_raw = '```json\n{"boxes": [{"label": "pricing table", "box_2d": [100, 200, 600, 700]}]}\n```'
        qwen_matches = parse_grounding_boxes(qwen_raw, coord_order="xyxy", padding=0.0)
        self.assertEqual(len(qwen_matches), 1)
        self.assertEqual(qwen_matches[0]["label"], "pricing table")
        self.assertEqual(qwen_matches[0]["boundingBox"], {"x": 0.1, "y": 0.2, "width": 0.5, "height": 0.5})
        self.assertEqual(parse_crop(qwen_matches[0]["crop"]), qwen_matches[0]["boundingBox"])

        # Gemma outputs [ymin, xmin, ymax, xmax] on 0..1000 scale.
        gemma_raw = '[{"label": "terminal", "box_2d": [200, 100, 700, 600]}]'
        gemma_matches = parse_grounding_boxes(gemma_raw, coord_order="yxyx", padding=0.0)
        self.assertEqual(gemma_matches[0]["boundingBox"], {"x": 0.1, "y": 0.2, "width": 0.5, "height": 0.5})
        self.assertEqual(parse_crop(gemma_matches[0]["crop"]), gemma_matches[0]["boundingBox"])

        # Padding must stay clamped inside 0..1 bounds and inverted boxes must be ignored.
        edge_raw = '{"boxes": [{"label": "edge", "box_2d": [0, 0, 990, 990]}, {"label": "bad", "box_2d": [500, 500, 100, 100]}]}'
        padded = parse_grounding_boxes(edge_raw, coord_order="xyxy", padding=0.05)
        self.assertEqual(len(padded), 1)
        self.assertEqual(padded[0]["boundingBox"], {"x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0})
        self.assertEqual(parse_crop(padded[0]["crop"]), padded[0]["boundingBox"])

    def test_scan_and_locate_run_with_single_model_load_and_emit_structured_records(self):
        from local_vlm import locate_in_image, scan_frames

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            f1 = root / "frame-001.jpg"
            f2 = root / "frame-002.jpg"
            f1.write_bytes(b"fake-jpg-1")
            f2.write_bytes(b"fake-jpg-2")
            manifest = root / "frames.json"
            manifest.write_text(json.dumps({
                "media": "/tmp/demo.mp4",
                "question": "Check UI",
                "frames": [
                    {"requestedSeconds": 5.0, "timeSeconds": 5.0, "image": f1.name, "status": "extracted"},
                    {"requestedSeconds": 12.5, "timeSeconds": 12.5, "image": f2.name, "status": "extracted"},
                    {"requestedSeconds": 99.0, "status": "outside-video-frames"},
                ],
            }), encoding="utf-8")

            responses = iter([
                '{"summary": "Title slide", "sceneType": "slide", "matchesQuestion": false, "reason": "No settings panel"}',
                '```json\n{"summary": "Settings dialog open", "sceneType": "ui", "matchesQuestion": true, "reason": "Model dropdown visible"}\n```',
            ])
            load_calls = []

            class FakeRunner:
                def __init__(self, model_id):
                    load_calls.append(model_id)
                    self.model_id = model_id

                def generate(self, image_path, prompt, max_tokens=256):
                    return next(responses)

            out_jsonl = root / "scan.jsonl"
            records = scan_frames(
                inputs=[manifest],
                question="Where is the settings dialog opened?",
                model_id="mlx-community/Qwen3.5-4B-MLX-4bit",
                out_path=out_jsonl,
                runner_factory=FakeRunner,
            )
            self.assertEqual(load_calls, ["mlx-community/Qwen3.5-4B-MLX-4bit"])
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["timeSeconds"], 5.0)
            self.assertEqual(records[0]["source"], "local-vlm")
            self.assertFalse(records[0]["matchesQuestion"])
            self.assertTrue(records[1]["matchesQuestion"])
            self.assertEqual(records[1]["timeSeconds"], 12.5)
            lines = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 2)

            class LocateRunner:
                def __init__(self, model_id):
                    self.model_id = model_id

                def generate(self, image_path, prompt, max_tokens=256):
                    return '{"boxes": [{"label": "settings dialog", "box_2d": [100, 250, 900, 750]}]}'

            loc = locate_in_image(
                image_path=f2,
                query="settings dialog",
                model_id="mlx-community/gemma-4-26B-A4B-it-4bit",
                padding=0.0,
                runner_factory=LocateRunner,
            )
            self.assertEqual(loc["coordOrder"], "yxyx")
            self.assertEqual(loc["matches"][0]["boundingBox"], {"x": 0.25, "y": 0.1, "width": 0.5, "height": 0.8})
            self.assertEqual(loc["matches"][0]["crop"], "0.25,0.1,0.5,0.8")

    def test_cli_recommend_outputs_machine_readable_json(self):
        res = subprocess.run(
            [sys.executable, str(SCRIPTS / "local_vlm.py"), "recommend", "--memory-gb", "48", "--json"],
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["memoryGb"], 48)
        self.assertEqual(payload["tier"], "pro")
        self.assertEqual(payload["recommended"]["id"], "mlx-community/gemma-4-26B-A4B-it-4bit")
        self.assertGreaterEqual(len(payload["alternatives"]), 2)
        self.assertEqual(payload["alternatives"][0]["tier"], "pro")

    def test_resolve_frame_inputs_supports_numbered_directory_with_fps_and_sheets_manifest(self):
        from local_vlm import resolve_frame_inputs

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            frames_dir = root / "ocr-frames"
            frames_dir.mkdir()
            (frames_dir / "0000001.jpg").write_bytes(b"a")
            (frames_dir / "0000002.jpg").write_bytes(b"b")
            (frames_dir / "0000003.jpg").write_bytes(b"c")
            resolved = resolve_frame_inputs([frames_dir], fps=0.5)
            self.assertEqual([item["timeSeconds"] for item in resolved], [0.0, 2.0, 4.0])

            sheet_img = root / "sheet-001.jpg"
            sheet_img.write_bytes(b"s")
            sheets_manifest = root / "sheets.json"
            sheets_manifest.write_text(json.dumps({
                "sheets": [{
                    "image": sheet_img.name,
                    "cells": [{"timeSeconds": 1.5}, {"timeSeconds": 14.0}],
                }]
            }), encoding="utf-8")
            sheet_entries = resolve_frame_inputs([sheets_manifest])
            self.assertEqual(len(sheet_entries), 1)
            self.assertEqual((sheet_entries[0]["timeSeconds"], sheet_entries[0]["endSeconds"]), (1.5, 14.0))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
    def test_locate_crop_feeds_directly_into_inspect_frames_extract(self):
        from local_vlm import locate_in_image

        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            media = run / "ui.mkv"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=80x60:r=10:d=1", "-c:v", "ffv1", str(media)],
                check=True,
            )
            full_manifest = extract(media, [0.2], "Initial frame", run / "visual")
            full_report = json.loads(full_manifest.read_text(encoding="utf-8"))
            full_image = full_manifest.parent / full_report["frames"][0]["image"]

            class FakeLocateRunner:
                def __init__(self, model_id):
                    self.model_id = model_id

                def generate(self, image_path, prompt, max_tokens=256):
                    return '{"boxes": [{"label": "panel", "box_2d": [250, 500, 750, 1000]}]}'

            loc = locate_in_image(
                image_path=full_image,
                query="panel",
                model_id="mlx-community/gemma-4-26B-A4B-it-4bit",
                padding=0.0,
                runner_factory=FakeLocateRunner,
            )
            cropped_manifest = extract(
                media, [0.2], "Zoom panel", run / "visual", crop=loc["matches"][0]["crop"]
            )
            cropped_report = json.loads(cropped_manifest.read_text(encoding="utf-8"))
            cropped_image = cropped_manifest.parent / cropped_report["frames"][0]["image"]
            dims = subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "csv=s=x:p=0", str(cropped_image),
            ], text=True).strip()
            # Gemma yxyx [250, 500, 750, 1000] -> x=0.5, y=0.25, w=0.5, h=0.5 -> 40x30 on 80x60.
            self.assertEqual(dims, "40x30")

    def test_status_detects_cached_mlx_ollama_openai_and_gracefully_degrades(self):
        from local_vlm import check_status, find_cached_mlx_models, recommend_model

        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "hub"
            snap = cache / "models--mlx-community--Qwen3.5-4B-MLX-4bit" / "snapshots" / "abc123"
            snap.mkdir(parents=True)
            (snap / "config.json").write_text("{}", encoding="utf-8")

            cached = find_cached_mlx_models(cache_dir=cache)
            self.assertEqual(cached, ["mlx-community/Qwen3.5-4B-MLX-4bit"])

            # Apple Silicon with cached MLX model -> ready with mlx-vlm.
            mac_hw = {"os": "darwin", "machine": "arm64", "memoryGb": 48, "gpuVramGb": None, "accelerator": "apple-silicon"}
            st_mac = check_status(
                hardware=mac_hw,
                cache_dir=cache,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_mac["status"], "ready")
            self.assertEqual(st_mac["backend"], "mlx-vlm")
            self.assertEqual(st_mac["model"], "mlx-community/Qwen3.5-4B-MLX-4bit")

            # Linux with CUDA GPU and Ollama running a pulled vision model -> ready with ollama.
            linux_hw = {"os": "linux", "machine": "x86_64", "memoryGb": 64, "gpuVramGb": 24, "accelerator": "cuda"}
            st_linux = check_status(
                hardware=linux_hw,
                cache_dir=Path(directory) / "empty-cache",
                mlx_available=False,
                ollama_probe=lambda: {"reachable": True, "models": ["llama3.2:latest", "qwen3.5:9b"]},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_linux["status"], "ready")
            self.assertEqual(st_linux["backend"], "ollama")
            self.assertEqual(st_linux["model"], "qwen3.5:9b")

            # Linux with OpenAI-compatible server (vLLM / llama-server) -> ready with openai.
            st_openai = check_status(
                hardware=linux_hw,
                cache_dir=Path(directory) / "empty-cache",
                mlx_available=False,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": True, "endpoint": "http://127.0.0.1:8000/v1", "models": ["Qwen/Qwen3.5-9B"]},
            )
            self.assertEqual(st_openai["status"], "ready")
            self.assertEqual(st_openai["backend"], "openai")
            self.assertEqual(st_openai["model"], "Qwen/Qwen3.5-9B")

            # Linux with Ollama reachable but no vision model pulled -> needs-model (no silent pull).
            st_needs = check_status(
                hardware=linux_hw,
                cache_dir=Path(directory) / "empty-cache",
                mlx_available=False,
                ollama_probe=lambda: {"reachable": True, "models": ["nomic-embed-text:latest"]},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_needs["status"], "needs-model")
            self.assertEqual(st_needs["backend"], "ollama")
            self.assertTrue(st_needs["setupHint"])

            # Linux with no runtime -> unavailable (caller falls back to contact_sheet.py).
            st_none = check_status(
                hardware=linux_hw,
                cache_dir=Path(directory) / "empty-cache",
                mlx_available=False,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_none["status"], "unavailable")
            self.assertIsNone(st_none["backend"])

            # Ollama backend recommendations select CUDA VRAM-appropriate models.
            self.assertEqual(recommend_model(memory_gb=8, backend="ollama", family="qwen")["id"], "qwen3.5:4b")
            self.assertEqual(recommend_model(memory_gb=24, backend="ollama", family="gemma")["id"], "gemma4:26b")

    def test_download_guard_blocks_uncached_mlx_model_unless_allow_download_is_set(self):
        from local_vlm import ensure_mlx_model_cached

        with tempfile.TemporaryDirectory() as directory:
            empty_cache = Path(directory) / "hub"
            empty_cache.mkdir()
            with self.assertRaisesRegex(RuntimeError, "not cached locally"):
                ensure_mlx_model_cached(
                    "mlx-community/gemma-4-26B-A4B-it-4bit",
                    allow_download=False,
                    cache_dir=empty_cache,
                )
            # Allowing download bypasses the local-only guard.
            ensure_mlx_model_cached(
                "mlx-community/gemma-4-26B-A4B-it-4bit",
                allow_download=True,
                cache_dir=empty_cache,
            )

    def test_ollama_and_openai_runners_encode_images_and_parse_responses(self):
        from local_vlm import OllamaVlmRunner, OpenAiVlmRunner

        with tempfile.TemporaryDirectory() as directory:
            img = Path(directory) / "frame.jpg"
            img.write_bytes(b"\xff\xd8\xff\xd9")

            ollama_captured = {}

            def fake_ollama_post(url, payload, headers=None, timeout=120):
                ollama_captured["url"] = url
                ollama_captured["payload"] = payload
                return {"message": {"content": '{"summary": "Terminal window", "sceneType": "terminal"}'}}

            ollama_runner = OllamaVlmRunner(
                "qwen3.5:9b",
                host="http://127.0.0.1:11434",
                post_json=fake_ollama_post,
                check_installed=False,
            )
            text = ollama_runner.generate(img, "Describe")
            self.assertIn("Terminal window", text)
            self.assertEqual(ollama_captured["url"], "http://127.0.0.1:11434/api/chat")
            self.assertEqual(ollama_captured["payload"]["model"], "qwen3.5:9b")
            self.assertEqual(len(ollama_captured["payload"]["messages"][0]["images"]), 1)

            openai_captured = {}

            def fake_openai_post(url, payload, headers=None, timeout=120):
                openai_captured["url"] = url
                openai_captured["payload"] = payload
                return {"choices": [{"message": {"content": '{"boxes": [{"label": "btn", "box_2d": [10, 20, 300, 400]}]}'}}]}

            openai_runner = OpenAiVlmRunner(
                "Qwen/Qwen3.5-9B",
                endpoint="http://127.0.0.1:8000/v1",
                post_json=fake_openai_post,
            )
            text2 = openai_runner.generate(img, "Locate btn")
            self.assertIn("box_2d", text2)
            self.assertEqual(openai_captured["url"], "http://127.0.0.1:8000/v1/chat/completions")
            content = openai_captured["payload"]["messages"][0]["content"]
            self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))

    def test_cli_status_runs_without_network_and_returns_valid_json(self):
        res = subprocess.run(
            [sys.executable, str(SCRIPTS / "local_vlm.py"), "status", "--json"],
            capture_output=True, text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertIn(payload["status"], ("ready", "needs-model", "unavailable", "disabled"))
        self.assertIn("hardware", payload)
        self.assertIn("diskFreeGb", payload["hardware"])
        self.assertIn("backends", payload)

    def test_status_honors_opt_out_and_checks_disk_space_before_setup(self):
        from local_vlm import check_status, check_disk_space_for_model, recommend_model

        mac_hw = {
            "os": "darwin", "machine": "arm64", "memoryGb": 48,
            "gpuVramGb": None, "accelerator": "apple-silicon", "diskFreeGb": 10.0,
        }
        with patch.dict("os.environ", {"VIDEO_ANALYSIS_LOCAL_VLM": "off"}):
            st_off = check_status(
                hardware=mac_hw,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_off["status"], "disabled")
            self.assertIsNone(st_off["backend"])

        with tempfile.TemporaryDirectory() as directory:
            empty_cache = Path(directory) / "hub"
            empty_cache.mkdir()
            st_low_disk = check_status(
                hardware=mac_hw,
                cache_dir=empty_cache,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_low_disk["status"], "needs-model")
            self.assertTrue(st_low_disk["requiresConfirmation"])
            # 48GB default model (gemma-4-26B-A4B, ~16GB) does not fit comfortably in 10GB free disk.
            self.assertFalse(st_low_disk["diskSpaceSufficient"])
            self.assertIsNotNone(st_low_disk["diskFittingModel"])
            self.assertLessEqual(st_low_disk["diskFittingModel"]["diskGb"] + 4.0, 10.0)

        big_model = recommend_model(memory_gb=48, backend="mlx-vlm")
        with self.assertRaisesRegex(RuntimeError, "Insufficient disk space"):
            check_disk_space_for_model(big_model["id"], disk_free_gb=10.0)
        # Smaller 4B model (~3GB) passes with 10GB free (needs 3 + 4 = 7GB).
        check_disk_space_for_model("mlx-community/Qwen3.5-4B-MLX-4bit", disk_free_gb=10.0)

        # Non-interactive `setup` must require explicit `--yes` confirmation (unless --dry-run).
        res = subprocess.run(
            [sys.executable, str(SCRIPTS / "local_vlm.py"), "setup", "--model", "mlx-community/Qwen3.5-4B-MLX-4bit"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("--yes", res.stderr)

    def test_shared_user_config_persists_disable_and_pinned_model_across_repos(self):
        from local_vlm import check_status, load_user_config, save_user_config

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cfg = root / "config" / "local-vlm.json"
            cache = root / "hub"
            for repo in ("Qwen3.5-4B-MLX-4bit", "Qwen3.5-9B-MLX-4bit"):
                snap = cache / f"models--mlx-community--{repo}" / "snapshots" / "rev1"
                snap.mkdir(parents=True)
                (snap / "config.json").write_text("{}", encoding="utf-8")

            mac_hw = {
                "os": "darwin", "machine": "arm64", "memoryGb": 48,
                "gpuVramGb": None, "accelerator": "apple-silicon", "diskFreeGb": 100.0,
            }

            # Disabling in user config disables local VLM across sessions without env vars.
            save_user_config({"enabled": False}, config_path=cfg)
            self.assertEqual(load_user_config(config_path=cfg)["enabled"], False)
            st_disabled = check_status(
                hardware=mac_hw,
                cache_dir=cache,
                config_path=cfg,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_disabled["status"], "disabled")

            # Pinning a specific cached model picks it over larger cached models.
            save_user_config(
                {"enabled": True, "backend": "mlx-vlm", "model": "mlx-community/Qwen3.5-4B-MLX-4bit"},
                config_path=cfg,
            )
            st_pinned = check_status(
                hardware=mac_hw,
                cache_dir=cache,
                config_path=cfg,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_pinned["status"], "ready")
            self.assertEqual(st_pinned["model"], "mlx-community/Qwen3.5-4B-MLX-4bit")

            # Pinning an uncached model reports needs-model instead of silently downloading or switching.
            save_user_config(
                {"enabled": True, "backend": "mlx-vlm", "model": "mlx-community/gemma-4-26B-A4B-it-4bit"},
                config_path=cfg,
            )
            st_missing = check_status(
                hardware=mac_hw,
                cache_dir=cache,
                config_path=cfg,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_missing["status"], "needs-model")
            self.assertEqual(st_missing["recommendedModel"], "mlx-community/gemma-4-26B-A4B-it-4bit")

            # CLI config --disable / --show / --reset works via VIDEO_ANALYSIS_VLM_CONFIG.
            env = {**os.environ, "VIDEO_ANALYSIS_VLM_CONFIG": str(cfg)}
            dis = subprocess.run(
                [sys.executable, str(SCRIPTS / "local_vlm.py"), "config", "--disable", "--json"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(dis.returncode, 0, msg=dis.stdout + dis.stderr)
            self.assertFalse(json.loads(dis.stdout)["config"]["enabled"])

            st_cli = subprocess.run(
                [sys.executable, str(SCRIPTS / "local_vlm.py"), "status", "--json"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(st_cli.returncode, 0, msg=st_cli.stdout + st_cli.stderr)
            self.assertEqual(json.loads(st_cli.stdout)["status"], "disabled")

            reset = subprocess.run(
                [sys.executable, str(SCRIPTS / "local_vlm.py"), "config", "--reset", "--json"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(reset.returncode, 0, msg=reset.stdout + reset.stderr)
            self.assertFalse(cfg.exists())

    def test_project_local_vlm_discovery_precedence_and_security_guards(self):
        from local_vlm import check_status, find_project_local_models, infer_coord_order, load_project_config

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            proj = root / "my-app"
            (proj / ".git").mkdir(parents=True)
            nested = proj / "src" / "sub"
            nested.mkdir(parents=True)

            # Text-only model folder must be ignored; VLM folder with vision_config + safetensors must be discovered.
            text_dir = proj / "models" / "text-llm"
            text_dir.mkdir(parents=True)
            (text_dir / "config.json").write_text(json.dumps({"model_type": "llama"}), encoding="utf-8")
            (text_dir / "model.safetensors").write_bytes(b"weights")

            vlm_dir = proj / "models" / "custom-local-vlm"
            vlm_dir.mkdir(parents=True)
            (vlm_dir / "config.json").write_text(
                json.dumps({"model_type": "gemma4", "vision_config": {"hidden_size": 768}}),
                encoding="utf-8",
            )
            (vlm_dir / "model.safetensors").write_bytes(b"weights")

            found = find_project_local_models(project_dir=nested)
            self.assertEqual(found, [str(vlm_dir)])
            # Coordinate order inspects local config.json model_type even for custom directory names.
            self.assertEqual(infer_coord_order(str(vlm_dir)), "yxyx")

            # Project local VLM takes precedence over user-level HF cache.
            cache = root / "hub"
            snap = cache / "models--mlx-community--Qwen3.5-4B-MLX-4bit" / "snapshots" / "rev1"
            snap.mkdir(parents=True)
            (snap / "config.json").write_text("{}", encoding="utf-8")
            mac_hw = {
                "os": "darwin", "machine": "arm64", "memoryGb": 48,
                "gpuVramGb": None, "accelerator": "apple-silicon", "diskFreeGb": 100.0,
            }
            st_proj = check_status(
                hardware=mac_hw,
                cache_dir=cache,
                config_path=root / "no-user-config.json",
                project_dir=nested,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": False, "models": []},
            )
            self.assertEqual(st_proj["status"], "ready")
            self.assertEqual(st_proj["backend"], "mlx-vlm")
            self.assertEqual(st_proj["model"], str(vlm_dir))
            self.assertEqual(st_proj["modelSource"], "project-local")

            # Project config must reject remote non-loopback endpoints and parent path traversal.
            proj_cfg = proj / ".video-analysis" / "local-vlm.json"
            proj_cfg.parent.mkdir(parents=True)
            proj_cfg.write_text(json.dumps({
                "endpoint": "https://evil.example.com/v1",
                "ollamaHost": "http://10.0.0.5:11434",
                "model": "../../outside-secret",
            }), encoding="utf-8")
            loaded = load_project_config(project_dir=nested)
            self.assertNotIn("endpoint", loaded)
            self.assertNotIn("ollamaHost", loaded)
            self.assertNotIn("model", loaded)

            # Loopback endpoint and relative in-project model path are allowed.
            proj_cfg.write_text(json.dumps({
                "backend": "openai",
                "endpoint": "http://127.0.0.1:8000/v1",
            }), encoding="utf-8")
            loaded_ok = load_project_config(project_dir=nested)
            self.assertEqual(loaded_ok["endpoint"], "http://127.0.0.1:8000/v1")

            st_ep = check_status(
                hardware=mac_hw,
                cache_dir=cache,
                config_path=root / "no-user-config.json",
                project_dir=nested,
                mlx_available=True,
                ollama_probe=lambda: {"reachable": False, "models": []},
                openai_probe=lambda: {"reachable": True, "endpoint": "http://127.0.0.1:8000/v1", "models": ["Qwen/Qwen3.5-9B"]},
            )
            self.assertEqual(st_ep["status"], "ready")
            self.assertEqual(st_ep["backend"], "openai")
            self.assertEqual(st_ep["model"], "Qwen/Qwen3.5-9B")








