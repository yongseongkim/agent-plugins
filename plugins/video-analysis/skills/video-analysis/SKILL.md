---
name: video-analysis
description: Analyze YouTube or local videos with captions, speech, and frames. Use for summaries, scene questions, or timestamped evidence that another task can reuse.
---

# Video analysis

Use the user's question to set the scope. Cover the whole video for a summary, or the relevant scene and its context for a specific question. Follow the caller's output format and retention policy. Answer in the user's language and preserve source wording.

## Build the timeline

Reuse media, metadata, tracks, and reviews for the same video ID and version. For a scene question, use chapters and captions to locate candidate times first. Run Whisper for missing speech or inspect images and OCR where the question depends on the screen. For a whole-video summary, cover the full timeline, including silent sections. Collect each needed track independently and keep the originals. See [collection](references/collection.md) for the working directory, inputs, and commands.

- **Manual vs auto caption gap-fill**: When manual captions exist, compare their active windows against auto-generated captions (or Whisper) and fill silent gaps (for example, embedded demo or example clips left out of manual subtitles) before concluding a section has no speech.
- **Lightweight visual-only media**: When captions already cover speech and media is needed only for visual verification, prefer a video-only 720p stream to cut download size and time.
- **Metadata & comments check**: Always inspect the video description and pinned/uploader comments for updated prompts, external links, deadlines, and sponsorship or affiliate disclosures.

Reuse `evidence_timeline.json` when its video ID and input fingerprint match. To rebuild it, set `SKILL` to this skill's absolute path and `RUN` to the video's working directory.

```sh
python3 "$SKILL/scripts/video_evidence.py" "$RUN" --video-id "$VIDEO_ID"
```

Check `sources` for missing, empty, failed, or duplicate tracks. For long timelines, read the relevant time windows in batches. In working notes, group consecutive samples with identical OCR text in the same position. Cite their original event indices and sample times. Keep gaps and layout changes visible.
`durationSeconds` is the latest end time among the text events, or zero when there are none.
Compare it with the media duration and inspect gaps when the answer depends on silent action.

## Interpret scenes

Use the title, description, and chapters for context. Split on changes in topic or action. For each section, identify what happened, cite the evidence, and note what still needs a visual check.

- Check unfamiliar names in Whisper against nearby speech, captions, and on-screen text. When a creator's reply names something in a timestamped viewer question, cite both texts and links. Use `null` for an unknown scene time, including description-only mentions. Comment posting dates are separate from playback time. Reserve zero for evidence at the start.
- Compare OCR `boundingBox` values across frames. Changing text in a stable area that follows speech suggests embedded captions. Reassess when the layout changes. Captions repeating speech can confirm the wording but count as one claim.
- Match the evidence to the claim. A shop sign establishes visibility. A visit or recommendation needs supporting action, speech, or creator commentary.
- **Enumerate lists completely and verify counts**: When a video catalogs techniques, compositions, steps, rules, or options (for example, "37 camera movements", "13 transitions", "5 styles"), list every item individually as a numbered entry (`1. Name (original/English label): explanation, visual example, [MM:SS]`) grouped under the video's categories rather than collapsing them into prose. Check that the extracted count matches the declared count in the title, chapters, or on-screen cards; if not, re-inspect the missing window.
- **Preserve source drift instead of overwriting**: When speech, on-screen UI/text, the description, and pinned comments disagree (for example, spoken label vs actual UI button text, filming-time prompt vs updated description prompt, or a title claiming free prompts that only live behind a pinned external link), record both and attribute each source explicitly.
- **Separate direct demos, inferences, omissions, and disclosures**: Distinguish what the creator directly demonstrated, what they inferred about another channel (and the evidence for that inference), what steps were skipped or unshown, and any sponsorship, paid ad, or affiliate link disclosed in the description or pinned comments.
- **Anchor numbers to context**: Pair costs, credit counts, durations, and speeds with their plan, unit, and calculation context; never fill in unverified numbers.

## Inspect frames when the answer depends on the image

If the tracks answer the question, cite them. For ambiguous text, conflicting numbers, or unspoken action, name the question and choose the relevant times. Do not rely on captions alone when encountering any of these **mandatory frame-check triggers**:

1. Model/version names, UI parameters, credits, playback speeds, or font names.
2. Deictic cues ("as shown here", "select option 1", "set it like this").
3. Music-only or sparse-speech segments carrying on-screen title cards or labels.
4. On-screen prompt text, code blocks, comparison tables, or architecture slides.
5. Suspected ASR garbling of proper nouns or truncated numbers.

For catalog, montage, or silent videos, use **two-stage visual inspection**. First run `contact_sheet.py` with ffmpeg scene-cut detection (`select='gt(scene,0.35)'`, sampling `+2–3s` into each clip) or spaced intervals (`--interval`) to tile sampled frames into `2×5` contact sheets for fast full-video review:

```sh
python3 "$SKILL/scripts/contact_sheet.py" "$VIDEO" --scene-threshold 0.35 \
  --offset 2.5 --cols 2 --rows 5 --out "$RUN/visual"
```

Then extract source-resolution frames (or normalized `--crop x,y,width,height` regions) only where small UI text, dense prompts, or fast transitions need verification:

```sh
python3 "$SKILL/scripts/inspect_frames.py" "$VIDEO" --at 378 380 382 \
  --question 'Which value changes, and when?' --out "$RUN/visual"
```

Open the images with an image viewer. Compare adjacent frames for motion, sample closer around fast changes, and zoom at source resolution for small labels. Even a static shot can contain a UI change. Cite the actual frame time from `frames.json` or `sheets.json` and preserve signs, decimals, and units. Distinguish what you saw from what you inferred. Mark anything unreadable or unavailable as unverified.

## Return evidence

For a direct question, give the answer. When the evidence comes from a scene, cite its playback time and link to it when available.
When summarizing a video without a caller-defined template, select the matching structure from [output profiles](references/profiles.md):

- `catalog`: per-category `1..N` full numbered list, count check against the declared total, and individual start-time links.
- `workflow`: steps `1..N`, tool/UI parameters, prompt rules, unit costs/credits, and troubleshooting.
- `teardown`: direct observations vs inferred claims with evidence, plus verification criteria and thresholds.
- `visual-breakdown`: fixed-interval or cut-based frame sequence plus a visual direction/technique breakdown.

Before returning a Markdown summary, run the **link and count audit** to verify that every `[MM:SS](...?t=SEC)` (or `[H:MM:SS](...?t=SEC)`) link satisfies exact second arithmetic and `SEC <= duration`, and that numbered lists have no skipped indices:

```sh
python3 "$SKILL/scripts/verify_markdown.py" "$SUMMARY_MD" --metadata "$RUN/metadata.json"
# Add --expected-count N when auditing a declared 1..N catalog list.
```

For reuse, write `analysis.json` in a purpose-specific directory using the [example and field names](references/analysis.json). Each analysis references the shared timeline.

- Include `videoId`, `purpose`, `timelineFingerprint` (the timeline's `inputFingerprint`), and `coverage` (scope, track status, gaps).
- Each entry in `sections[]` carries `startSeconds`, `endSeconds`, `summary`, and `evidence`. Cite a file and event index, a comment link, or an actual frame time.
- In `visualChecks[]`, record the question, source time, observations, and unresolved details. Keep the original video link and time if the caller discards local media.
- Use `findings[]` for conclusions and their evidence. Identify the action or statement supporting each inference. Leave downstream review and storage to the caller.
