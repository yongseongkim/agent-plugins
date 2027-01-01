# Local VLM triage and grounding

Use a local VLM (Vision-Language Model) as an optional accelerator to narrow large frame sets and locate non-text UI regions before opening images in the main agent context.
When no local VLM is installed or cached on the machine, fall back directly to `contact_sheet.py` and `inspect_frames.py` without blocking the analysis or triggering silent multi-GB downloads.

## Check availability first (`status`)

Always check readiness before calling `scan` or `locate`.
`status` inspects project-local VLM checkpoints (`models/`, `.models/`, `weights/` containing `config.json` with vision config and weight files) and `.video-analysis/local-vlm.json`, then falls back to shared user caches (`$HF_HUB_CACHE` / `~/.cache/huggingface/hub`), a local Ollama server (`$OLLAMA_HOST` or `http://127.0.0.1:11434`), and any configured OpenAI-compatible local server (`$VIDEO_ANALYSIS_VLM_ENDPOINT`, such as vLLM, `llama-server`, SGLang, or LM Studio) without downloading weights:

```sh
python3 "$SKILL/scripts/local_vlm.py" status --json
```

Interpret `status`:

- `ready`: A local runtime and at least one compatible vision model are already available locally.
  Proceed with `scan` or `locate` (`--backend auto` picks the ready backend and model automatically).
- `needs-model`: A runtime exists (`mlx-vlm` on Apple Silicon, or `ollama` on Linux/macOS), but no vision model is cached or pulled yet.
  Always confirm with the user—showing `recommendedModel`, its estimated disk footprint (`recommendedModelDiskGb`), and current free disk space (`diskFreeGb`)—before running `setup --yes` or `--allow-download`.
  When `diskSpaceSufficient` is `false`, propose the smaller `diskFittingModel` or skip local VLM and continue with `contact_sheet.py` and `inspect_frames.py`.
- `disabled`: Opted out via `~/.config/video-analysis/local-vlm.json` (`local_vlm.py config --disable`) or `VIDEO_ANALYSIS_LOCAL_VLM=off`.
  Skip local VLM silently without asking to install models.
- `unavailable`: No supported local VLM runtime is reachable.
  Fall back silently to `contact_sheet.py` and `inspect_frames.py`.

By default, `scan` and `locate` refuse uncached downloads (`allow_download=False`), and `setup` refuses non-interactive downloads unless `--yes` is passed after user confirmation and free disk space covers the model size plus 4 GB of headroom.
Model weights live in shared per-user caches (`~/.cache/huggingface/hub` or the local Ollama store) unless a project already provides a local VLM checkpoint under `models/`, `.models/`, or `weights/`.
Precedence is: CLI flags > environment variables > project config (`.video-analysis/local-vlm.json`) and project-local checkpoints > user config (`~/.config/video-analysis/local-vlm.json`) and shared caches.
To protect against untrusted repositories, project configs only allow loopback URLs (`localhost`, `127.0.0.1`, `::1`) for `endpoint`/`ollamaHost` and local model paths inside the project root.

Use `config` to disable local VLM globally, pin a project or user backend/model, or inspect and reset saved preferences:

```sh
# Disable local VLM across all repos/sessions on this machine
python3 "$SKILL/scripts/local_vlm.py" config --disable

# Pin a project-local VLM or local server in .video-analysis/local-vlm.json
python3 "$SKILL/scripts/local_vlm.py" config --project --backend openai --endpoint http://127.0.0.1:8000/v1

# Pin a specific cached model or backend in ~/.config/video-analysis/local-vlm.json
python3 "$SKILL/scripts/local_vlm.py" config --enable --backend mlx-vlm --model mlx-community/Qwen3-VL-8B-Instruct-4bit

# Inspect or clear saved preferences
python3 "$SKILL/scripts/local_vlm.py" config
python3 "$SKILL/scripts/local_vlm.py" config --project
python3 "$SKILL/scripts/local_vlm.py" config --reset
```

## When to use local VLM

Use `local_vlm.py` when `status` is `ready` and:

- A long, montage, or silent video produces many candidate frames (typically 6 or more frames or multiple contact sheets) that would otherwise bloat the main context.
- You need bounding boxes for non-text visual targets (charts, dialogs, panels, icons, storefronts, speaker actions) that Vision OCR does not locate, so you can pass `--crop` directly to `inspect_frames.py`.

Skip local VLM when:

- Only 1–3 frames need a quick check: model startup time outweighs the token savings.
- Final verification of small UI numbers, decimals, code, or exact prompt wording is required: use local VLM to locate or narrow candidates, then open the cropped source-resolution frame directly to confirm.

Tag observations that come only from `local_vlm.py` as `local-vlm`.
Promote a fact to `frame` only after opening the extracted image directly.

## Supported backends

| Backend | Platforms | Dependencies | Local server / cache |
| --- | --- | --- | --- |
| `mlx-vlm` | macOS Apple Silicon | `uv run --with mlx-vlm` | Hugging Face cache (`$HF_HUB_CACHE` / `~/.cache/huggingface/hub`) |
| `ollama` | Linux (CUDA / ROCm / CPU) & macOS | Python stdlib only | Local Ollama (`/api/tags`, `/api/chat`) |
| `openai` | Linux (vLLM, `llama-server`, SGLang) & macOS (LM Studio) | Python stdlib only | Local OpenAI-compatible server (`--endpoint` or `$VIDEO_ANALYSIS_VLM_ENDPOINT`) |

## Recommended models

Run `recommend` to inspect the current machine's memory or GPU VRAM (Video RAM) and suggested models without downloading weights:

```sh
python3 "$SKILL/scripts/local_vlm.py" recommend --all
# Simulate Linux CUDA / Ollama recommendations for a 24 GB GPU:
python3 "$SKILL/scripts/local_vlm.py" recommend --backend ollama --memory-gb 24
```

### Apple Silicon (`mlx-vlm`)

| Unified memory | Tier | Qwen (`mlx-community`) | Gemma (`mlx-community`) | Approx. RAM | Best for |
| --- | --- | --- | --- | --- | --- |
| 8–12 GB | `tiny` | `Qwen3.5-2B-MLX-4bit` | `gemma-4-e2b-it-OptiQ-4bit` | 2–4 GB | Minimal hardware, fast coarse triage |
| 16 GB | `fast` | `Qwen3.5-4B-MLX-4bit` | `gemma-4-e4b-it-4bit` | 3.5–6 GB | Bulk scene scan, candidate filtering, basic grounding |
| 24 GB | `balanced` | `Qwen3.5-9B-MLX-4bit` | `gemma-4-12B-4bit` | 6.5–9 GB | Reliable UI/object grounding and screen summaries |
| 32 GB | `moe-fast` | `Qwen3-VL-30B-A3B-Instruct-4bit` | `gemma-4-26B-A4B-it-4bit` | 16–21 GB | Fast MoE (Mixture of Experts, 3B–4B active) with strong grounding |
| 36–48 GB | `pro` | `Qwen3.5-27B-4bit` *(dense)*<br>`Qwen3-VL-30B-A3B-Instruct-4bit` *(fast MoE)* | `gemma-4-26B-A4B-it-4bit` *(default fast)*<br>`gemma-4-31b-it-4bit` *(dense)* | 16–22 GB | High-accuracy grounding (`26B-A4B`) and dense chart/UI inspection (`27B`/`31B`) |
| 64 GB+ | `max` | `Qwen4-35B-A3B-4bit` | `gemma-4-31b-it-8bit` | 35–38 GB | Full-precision grounding, long multi-frame context (`Qwen4` includes a 20.5B n-gram table; ~22 GB only with SSD offloading) |

### Linux / NVIDIA GPU (`ollama`, `openai`)

| GPU VRAM | Tier | Qwen (`ollama`) | Gemma (`ollama`) | Approx. VRAM | Best for |
| --- | --- | --- | --- | --- | --- |
| 4 GB / CPU | `tiny` | `qwen3.5:2b` | `gemma4:e2b` | 2–4 GB | Minimal GPU or CPU fallback |
| 6–8 GB | `fast` | `qwen3.5:4b` | `gemma4:e4b` | 3.5–6 GB | Fast bulk scan and basic grounding |
| 12–16 GB | `balanced` | `qwen3.5:9b` | `gemma4:12b` | 6.5–10 GB | Stable UI/object grounding and multilingual screens |
| 24 GB | `pro` | `qwen3.5:27b` | `gemma4:26b` *(fast MoE)*<br>`gemma4:31b` *(dense)* | 16–22 GB | High-accuracy grounding and complex charts/UI |
| 48 GB+ | `max` | `qwen4:35b` | `gemma4:31b` | 35–38 GB | Full-context multi-frame grounding |

## One-time optional setup

Install a model only after confirming storage space with the user.
Run `--dry-run` to preview the model size and current free disk space, then pass `--yes` once confirmed:

```sh
# Apple Silicon (mlx-vlm)
uv run --with mlx-vlm python "$SKILL/scripts/local_vlm.py" setup --dry-run
uv run --with mlx-vlm python "$SKILL/scripts/local_vlm.py" setup --yes

# Linux / macOS (Ollama)
python3 "$SKILL/scripts/local_vlm.py" setup --backend ollama --dry-run
python3 "$SKILL/scripts/local_vlm.py" setup --backend ollama --yes
```

Behind a TLS-inspecting proxy on macOS, export `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE` to the combined CA bundle described in [collection](collection.md#blocked-downloads) before downloading weights.

## Commands

With `--backend ollama` or `--backend openai`, `local_vlm.py` runs directly under `python3` using only the Python standard library.
With `--backend mlx-vlm`, run via `uv run --with mlx-vlm python`.

### 1. Triage many frames (`scan`)

`scan` loads the model once (for `mlx-vlm`) or queries the local server across an image list, a numbered frame directory (`--fps`), `frames.json`, or `sheets.json`, and writes structured JSONL records tagged `source: "local-vlm"`.

```sh
# Linux / Ollama or local OpenAI-compatible server:
python3 "$SKILL/scripts/local_vlm.py" scan \
  "$RUN/visual/inspection-*/frames.json" \
  --question "Where does the pricing settings dialog open?" \
  --out "$RUN/visual/local_vlm_scan.jsonl"

# Apple Silicon (mlx-vlm):
uv run --with mlx-vlm python "$SKILL/scripts/local_vlm.py" scan \
  "$RUN/visual/inspection-*/frames.json" \
  --question "Where does the pricing settings dialog open?" \
  --out "$RUN/visual/local_vlm_scan.jsonl"
```

Filter positive candidates before opening full-resolution frames:

```sh
jq -c 'select(.matchesQuestion == true) | {time: .timeSeconds, summary, reason}' \
  "$RUN/visual/local_vlm_scan.jsonl"
```

### 2. Locate and crop a region (`locate`)

`locate` asks the local VLM for 0–1000 normalized bounding boxes, converts model-specific axis order (`xyxy` for Qwen, `yxyx` for Gemma) into `0..1` `x,y,width,height` with `--padding` (default `0.02`), and outputs a `--crop` string compatible with `inspect_frames.py`.

```sh
# Linux (Ollama) or local vLLM / llama-server (--endpoint http://127.0.0.1:8000/v1):
CROP=$(python3 "$SKILL/scripts/local_vlm.py" locate \
  "$RUN/visual/inspection-example/frame-0001-000001.jpg" \
  --query "pricing table" --crop-only)

python3 "$SKILL/scripts/inspect_frames.py" "$VIDEO" --at 378 \
  --crop "$CROP" --question "Verify exact tier prices" --out "$RUN/visual"
```

Pass `--backend mlx-vlm|ollama|openai`, `--endpoint`, `--ollama-host`, `--model`, `--tier`, `--family qwen|gemma`, `--prefer fast|quality`, or `--coord-order xyxy|yxyx` to override automatic selection.
If no local VLM is ready or `locate` finds no box, fall back to `contact_sheet.py` and direct frame inspection.
