# Output profiles by video type

Use the caller's requested format when one is given.
Otherwise pick the profile that matches the video's primary structure so summaries stay complete and verifiable.
Answer in the user's language and preserve original source labels, UI strings, and numbers.

## `catalog` — Enumerated techniques, compositions, edits, or options

Use when a video lists a declared set of items (for example, "37 camera movements", "13 transitions", or "5 lighting styles").

- **Structure**: Group items under the video's own categories and list every item individually as a continuous `1..N` numbered sequence across categories:
  `1. Name (original/English label): explanation, visual example, [MM:SS](...?t=SEC)`
- **Completeness audit**: Compare the extracted item count against the declared total in the title, chapters, or on-screen cards.
  When the counts differ, re-inspect the timeline gap or contact sheet before finalizing.
- **Visual sampling**: Prefer `contact_sheet.py --scene-threshold 0.35 --offset 2.5` to scan every clip quickly, then inspect source-resolution frames for small title cards or labels.
- **Verification**: Run `verify_markdown.py --metadata "$RUN/metadata.json" --expected-count N`.

## `workflow` — Tutorials, builds, and production pipelines

Use when a video walks through an end-to-end process, tool setup, or creative pipeline.

- **Structure**:
  1. **Overview & prerequisites**: Target output, tools/models with exact versions, and any disclosed sponsorships or external resource links from the description or pinned comments.
  2. **Steps `1..N`**: Numbered sequential stages with exact tool/UI parameter values, shortcuts, playback speeds, and timestamp links.
  3. **Prompts & rules**: Exact on-screen prompts, templates, or configuration rules; record both filming-time and updated description/comment versions when they differ.
  4. **Costs & timing**: Anchor every price, credit count, duration, or speed to its plan, unit, and calculation context; mark unshown numbers as unverified.
  5. **Troubleshooting & omitted steps**: Failure modes the creator addressed and any steps skipped on screen.
- **Visual sampling**: Trigger frame checks on model versions, UI parameter panels, prompt text, code blocks, and deictic cues ("set it like this").
- **Verification**: Run `verify_markdown.py --metadata "$RUN/metadata.json"`.

## `teardown` — Reverse-engineering, audits, and case studies

Use when a creator analyzes another channel, product, strategy, or external example.

- **Structure**:
  1. **Direct observations**: What the creator directly demonstrated or showed on screen, cited with playback times.
  2. **Inferences & supporting evidence**: Claims the creator inferred about another channel or system, paired with the specific evidence shown (and noting what was not verified directly).
  3. **Criteria, metrics, & thresholds**: Enumerated checklist of rules, benchmarks, or decision thresholds with their exact units and context.
  4. **Omissions & disclosures**: Unshown intermediate steps plus any paid sponsorship, ad, or affiliate link from the video, description, or pinned comments.
- **Source drift**: Keep conflicting claims between narration, on-screen slides, description, and pinned comments side by side with explicit attribution.
- **Verification**: Run `verify_markdown.py --metadata "$RUN/metadata.json"`.

## `visual-breakdown` — Silent, music-driven, or visual staging pieces

Use when speech is absent or sparse and meaning comes from visual staging, pacing, editing, or on-screen title cards.

- **Structure**:
  1. **Fixed-interval or cut-based frame sequence**: Chronological shot/beat list with start times (`[MM:SS]`), framing, motion, lighting/color cues, and any on-screen labels.
  2. **Visual techniques & direction**: Enumerated breakdown of recurring staging, transition, camera, or typography techniques linked to their example timestamps.
- **Visual sampling**: Run `contact_sheet.py --interval SEC` (for steady pacing) or `--scene-threshold 0.35 --offset 2.5` (for cut-driven montages) first, then use `inspect_frames.py` (with `--crop` when needed) to verify fine on-screen text or subtle motion.
- **Verification**: Run `verify_markdown.py --media "$VIDEO"` (or `--duration SEC`).

## Mixing profiles

When a video combines structures (for example, a `workflow` tutorial that includes a `catalog` of 8 presets), keep the primary profile's top-level layout and embed the secondary profile's required checklist (such as a complete `1..8` enumerated preset list) inside the relevant section.
