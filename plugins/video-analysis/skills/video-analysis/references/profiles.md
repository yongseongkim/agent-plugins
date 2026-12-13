# Output profiles

Use the caller's requested format when one is given.
For whole-video summaries, open with the shared source and timeline sections below, then organize the takeaways with the profile that fits the video's primary structure.
Answer in the user's language and preserve original labels, UI strings, and numbers.

## Shared opening sections

1. Source context: title, duration, and key items from the description and pinned or uploader comments (updated prompts, external links, deadlines, sponsorship or affiliate disclosures).
2. Timeline fact log: continuous `00:00` to end-of-video breakdown weighted by the title, description, chapters, and user question.
   - Low-relevance segments (intro, sponsor read, channel plug, banter, outro): one line with time range, role, and source (`[00:00–00:42] Intro and sponsor read (captions)`).
   - Core segments: concrete speech, on-screen actions, UI values, and unresolved visual notes with source tags (`captions`, `whisper`, `OCR`, `frame`).

## catalog

For videos enumerating techniques, compositions, edits, or options (such as "37 camera movements" or "5 styles").

- Group items under the video's categories as a continuous `1..N` numbered list:
  `1. Name (original label): explanation, visual example, [MM:SS](...?t=SEC)`
- Reconcile the item count against the title, chapters, on-screen cards, and timeline log; re-inspect missing windows on mismatch.
- Scan clips with `contact_sheet.py --scene-threshold 0.35 --offset 2.5`, then verify small cards at source resolution.
- Audit with `verify_markdown.py --metadata "$RUN/metadata.json" --expected-count N`.

## workflow

For tutorials, builds, and production pipelines.

- Overview and prerequisites: target output, exact tool/model versions, and disclosed sponsorships or external links.
- Steps `1..N`: sequential stages with exact UI parameters, shortcuts, playback speeds, and timestamp links.
- Prompts and rules: exact on-screen prompts or config rules, keeping filming-time and updated description/comment versions separate when they differ.
- Costs and timing: pair every price, credit count, duration, or speed with its plan, unit, and calculation context; mark unshown figures unverified.
- Troubleshooting and omissions: creator-noted failure modes and skipped steps.
- Audit with `verify_markdown.py --metadata "$RUN/metadata.json"`.

## teardown

For reverse-engineering, audits, and case studies.

- Direct observations: what the creator showed on screen, with playback times.
- Inferences and evidence: claims about another channel or system paired with the shown evidence and what remains unverified.
- Criteria and thresholds: enumerated rules, metrics, and decision thresholds with units and context.
- Omissions, source drift, and disclosures: unshown steps, attributed disagreements across sources, and paid ads, sponsorships, or affiliate links.
- Audit with `verify_markdown.py --metadata "$RUN/metadata.json"`.

## visual-breakdown

For silent, music-driven, or cut-driven visual pieces.

- Frame sequence: chronological shot or beat list with start times (`[MM:SS]`), framing, motion, lighting/color cues, and on-screen labels (replaces or expands the timeline log when speech is absent).
- Visual techniques: enumerated staging, camera, transition, or typography techniques linked to example timestamps.
- Sample with `contact_sheet.py --interval SEC` or `--scene-threshold 0.35 --offset 2.5`, then zoom with `inspect_frames.py` (with `--crop` as needed).
- Audit with `verify_markdown.py --media "$VIDEO"` (or `--duration SEC`).

## Mixed videos

Keep the primary profile's top-level layout and embed the secondary checklist (for example, a complete `1..N` preset list inside a `workflow` tutorial) in the relevant section.
