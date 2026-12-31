"""Cross-platform local VLM helper for status checks, model recommendation, frame triage, and crop grounding."""

import argparse
import base64
import importlib.util
import json
import math
import mimetypes
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from video_evidence import write_json


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
TIERS = ("tiny", "fast", "balanced", "moe-fast", "pro", "max")
FAMILIES = ("auto", "qwen", "gemma")
PREFERENCES = ("fast", "quality")
COORD_ORDERS = ("auto", "xyxy", "yxyx")
BACKENDS = ("auto", "mlx-vlm", "ollama", "openai")

DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DISK_HEADROOM_GB = 4.0
DISABLED_ENV_VALUES = {"0", "false", "no", "off", "disable", "disabled"}
ENABLED_ENV_VALUES = {"1", "true", "yes", "on", "enable", "enabled"}
CONFIG_KEYS = ("enabled", "backend", "model", "endpoint", "ollamaHost")
PROJECT_CONFIG_REL = Path(".video-analysis") / "local-vlm.json"
PROJECT_MODEL_DIRS = ("models", ".models", "weights")
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
VISION_CONFIG_KEYS = ("vision_config", "visual", "vision_tower")
VISION_MODEL_RE = re.compile(
    r"(qwen3\.5|qwen4|qwen3-vl|qwen2\.5-?vl|qwen2-?vl|gemma-?4|gemma-?3(?!-text)|"
    r"llava|minicpm-v|internvl|molmo|pixtral|moondream|smolvlm|bakllava|llama3\.2-vision)",
    re.IGNORECASE,
)

# Apple Silicon 통합 메모리(mlx-vlm) 기준 모델 레지스트리.
# Qwen 계열은 [x1, y1, x2, y2], Gemma 계열은 [y1, x1, y2, x2] (0..1000 정규화)를 기본 좌표 순서로 둔다.
MODEL_CATALOG = (
    {
        "id": "mlx-community/Qwen3.5-2B-MLX-4bit",
        "backend": "mlx-vlm",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "tiny",
        "minMemoryGb": 8,
        "estimatedRamGb": "2–3",
        "diskGb": 1.8,
        "coordOrder": "xyxy",
        "notes": "8GB 최소 사양, 대량 컷 1차 분류·간단한 화면 설명",
    },
    {
        "id": "mlx-community/gemma-4-e2b-it-OptiQ-4bit",
        "backend": "mlx-vlm",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "tiny",
        "minMemoryGb": 8,
        "estimatedRamGb": "3–4",
        "diskGb": 3.2,
        "coordOrder": "yxyx",
        "notes": "8–12GB 경량 멀티모달(이미지+오디오), OptiQ 혼합 정밀도 4-bit",
    },
    {
        "id": "mlx-community/Qwen3.5-4B-MLX-4bit",
        "backend": "mlx-vlm",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "fast",
        "minMemoryGb": 16,
        "estimatedRamGb": "3.5–4.5",
        "diskGb": 3.0,
        "coordOrder": "xyxy",
        "notes": "16GB 기본 권장, 빠른 대량 스캔·후보 필터링·기본 위치 파악",
    },
    {
        "id": "mlx-community/gemma-4-e4b-it-4bit",
        "backend": "mlx-vlm",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "fast",
        "minMemoryGb": 16,
        "estimatedRamGb": "5–6",
        "diskGb": 5.0,
        "coordOrder": "yxyx",
        "notes": "16GB 멀티모달(이미지+오디오), 네이티브 bbox grounding 지원",
    },
    {
        "id": "mlx-community/Qwen3.5-9B-MLX-4bit",
        "backend": "mlx-vlm",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "balanced",
        "minMemoryGb": 24,
        "estimatedRamGb": "6.5–7.5",
        "diskGb": 6.0,
        "coordOrder": "xyxy",
        "notes": "24GB 기본 권장, 안정적인 UI/객체 grounding·한국어 화면 판독",
    },
    {
        "id": "mlx-community/gemma-4-12B-4bit",
        "backend": "mlx-vlm",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "balanced",
        "minMemoryGb": 24,
        "estimatedRamGb": "8–9",
        "diskGb": 7.5,
        "coordOrder": "yxyx",
        "notes": "24GB 인코더 통합 멀티모달, 화면 요약·위치 파악 균형",
    },
    {
        "id": "mlx-community/gemma-4-26B-A4B-it-4bit",
        "backend": "mlx-vlm",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "moe-fast",
        "minMemoryGb": 32,
        "estimatedRamGb": "16–18",
        "diskGb": 16.0,
        "coordOrder": "yxyx",
        "notes": "32–48GB 고속 MoE(활성 4B), 속도와 정밀 grounding 균형 최상",
    },
    {
        "id": "mlx-community/Qwen3-VL-30B-A3B-Instruct-4bit",
        "backend": "mlx-vlm",
        "family": "qwen",
        "series": "Qwen3-VL",
        "tier": "moe-fast",
        "minMemoryGb": 32,
        "estimatedRamGb": "19–21",
        "diskGb": 18.0,
        "coordOrder": "xyxy",
        "notes": "32–48GB 고속 MoE(활성 3B), Qwen 계보 정밀 UI grounding",
    },
    {
        "id": "mlx-community/Qwen3.5-27B-4bit",
        "backend": "mlx-vlm",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "pro",
        "minMemoryGb": 36,
        "estimatedRamGb": "18–20",
        "diskGb": 16.5,
        "coordOrder": "xyxy",
        "notes": "36–48GB Dense 정밀 모델, 복잡한 차트·표·다국어 UI 판독",
    },
    {
        "id": "mlx-community/gemma-4-31b-it-4bit",
        "backend": "mlx-vlm",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "pro",
        "minMemoryGb": 36,
        "estimatedRamGb": "20–22",
        "diskGb": 18.5,
        "coordOrder": "yxyx",
        "notes": "36–48GB Dense 플래그십, 복잡한 시각 추론·세밀한 장면 분석",
    },
    {
        "id": "mlx-community/Qwen4-35B-A3B-4bit",
        "backend": "mlx-vlm",
        "family": "qwen",
        "series": "Qwen4",
        "tier": "max",
        "minMemoryGb": 64,
        "estimatedRamGb": "35–36",
        "diskGb": 34.0,
        "coordOrder": "xyxy",
        "notes": "64GB+ 권장 MoE(활성 3.8B, 20.5B n-gram 테이블 포함; SSD 오프로딩 시 ~22GB), 1M 컨텍스트·2D/3D grounding",
    },
    {
        "id": "mlx-community/gemma-4-31b-it-8bit",
        "backend": "mlx-vlm",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "max",
        "minMemoryGb": 64,
        "estimatedRamGb": "35–38",
        "diskGb": 34.0,
        "coordOrder": "yxyx",
        "notes": "64GB+ 8-bit 고정밀 Dense, 양자화 손실 최소화",
    },
)

# Linux(CUDA/ROCm/CPU) 및 macOS 공용 Ollama 모델 레지스트리(VRAM GiB 기준).
OLLAMA_CATALOG = (
    {
        "id": "qwen3.5:2b",
        "backend": "ollama",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "tiny",
        "minMemoryGb": 4,
        "estimatedRamGb": "2–3",
        "diskGb": 1.8,
        "coordOrder": "xyxy",
        "notes": "4GB VRAM / CPU 경량 1차 분류",
    },
    {
        "id": "gemma4:e2b",
        "backend": "ollama",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "tiny",
        "minMemoryGb": 4,
        "estimatedRamGb": "3–4",
        "diskGb": 3.2,
        "coordOrder": "yxyx",
        "notes": "4–6GB VRAM 경량 멀티모달",
    },
    {
        "id": "qwen3.5:4b",
        "backend": "ollama",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "fast",
        "minMemoryGb": 6,
        "estimatedRamGb": "3.5–4.5",
        "diskGb": 3.0,
        "coordOrder": "xyxy",
        "notes": "6–8GB VRAM 기본 권장, 빠른 대량 스캔·기본 위치 파악",
    },
    {
        "id": "gemma4:e4b",
        "backend": "ollama",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "fast",
        "minMemoryGb": 8,
        "estimatedRamGb": "5–6",
        "diskGb": 5.0,
        "coordOrder": "yxyx",
        "notes": "8GB VRAM 멀티모달, 네이티브 bbox grounding",
    },
    {
        "id": "qwen3.5:9b",
        "backend": "ollama",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "balanced",
        "minMemoryGb": 12,
        "estimatedRamGb": "6.5–8",
        "diskGb": 6.0,
        "coordOrder": "xyxy",
        "notes": "12–16GB VRAM 권장, 안정적인 UI grounding·한국어 판독",
    },
    {
        "id": "gemma4:12b",
        "backend": "ollama",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "balanced",
        "minMemoryGb": 12,
        "estimatedRamGb": "8–10",
        "diskGb": 7.5,
        "coordOrder": "yxyx",
        "notes": "12–16GB VRAM 균형형 멀티모달",
    },
    {
        "id": "gemma4:26b",
        "backend": "ollama",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "pro",
        "minMemoryGb": 24,
        "estimatedRamGb": "16–18",
        "diskGb": 16.0,
        "coordOrder": "yxyx",
        "notes": "24GB VRAM 고속 MoE(26B-A4B), 속도·정밀 grounding 균형",
    },
    {
        "id": "qwen3.5:27b",
        "backend": "ollama",
        "family": "qwen",
        "series": "Qwen3.5",
        "tier": "pro",
        "minMemoryGb": 24,
        "estimatedRamGb": "18–20",
        "diskGb": 16.5,
        "coordOrder": "xyxy",
        "notes": "24GB VRAM Dense 정밀 모델, 복잡한 차트·표·UI 판독",
    },
    {
        "id": "gemma4:31b",
        "backend": "ollama",
        "family": "gemma",
        "series": "Gemma 4",
        "tier": "pro",
        "minMemoryGb": 24,
        "estimatedRamGb": "20–22",
        "diskGb": 18.5,
        "coordOrder": "yxyx",
        "notes": "24GB+ VRAM Dense 플래그십",
    },
    {
        "id": "qwen4:35b",
        "backend": "ollama",
        "family": "qwen",
        "series": "Qwen4",
        "tier": "max",
        "minMemoryGb": 48,
        "estimatedRamGb": "35–36",
        "diskGb": 34.0,
        "coordOrder": "xyxy",
        "notes": "48GB+ VRAM MoE(35B-A3B), 2D/3D grounding·긴 컨텍스트",
    },
)

MODEL_BY_ID = {entry["id"]: entry for entry in (*MODEL_CATALOG, *OLLAMA_CATALOG)}

# (tier, family, prefer) -> MLX model ID
SELECTION_TABLE = {
    ("tiny", "auto", "fast"): "mlx-community/Qwen3.5-2B-MLX-4bit",
    ("tiny", "auto", "quality"): "mlx-community/gemma-4-e2b-it-OptiQ-4bit",
    ("tiny", "qwen", "fast"): "mlx-community/Qwen3.5-2B-MLX-4bit",
    ("tiny", "qwen", "quality"): "mlx-community/Qwen3.5-2B-MLX-4bit",
    ("tiny", "gemma", "fast"): "mlx-community/gemma-4-e2b-it-OptiQ-4bit",
    ("tiny", "gemma", "quality"): "mlx-community/gemma-4-e2b-it-OptiQ-4bit",
    ("fast", "auto", "fast"): "mlx-community/Qwen3.5-4B-MLX-4bit",
    ("fast", "auto", "quality"): "mlx-community/gemma-4-e4b-it-4bit",
    ("fast", "qwen", "fast"): "mlx-community/Qwen3.5-4B-MLX-4bit",
    ("fast", "qwen", "quality"): "mlx-community/Qwen3.5-4B-MLX-4bit",
    ("fast", "gemma", "fast"): "mlx-community/gemma-4-e4b-it-4bit",
    ("fast", "gemma", "quality"): "mlx-community/gemma-4-e4b-it-4bit",
    ("balanced", "auto", "fast"): "mlx-community/Qwen3.5-9B-MLX-4bit",
    ("balanced", "auto", "quality"): "mlx-community/gemma-4-12B-4bit",
    ("balanced", "qwen", "fast"): "mlx-community/Qwen3.5-9B-MLX-4bit",
    ("balanced", "qwen", "quality"): "mlx-community/Qwen3.5-9B-MLX-4bit",
    ("balanced", "gemma", "fast"): "mlx-community/gemma-4-12B-4bit",
    ("balanced", "gemma", "quality"): "mlx-community/gemma-4-12B-4bit",
    ("moe-fast", "auto", "fast"): "mlx-community/gemma-4-26B-A4B-it-4bit",
    ("moe-fast", "auto", "quality"): "mlx-community/gemma-4-26B-A4B-it-4bit",
    ("moe-fast", "qwen", "fast"): "mlx-community/Qwen3-VL-30B-A3B-Instruct-4bit",
    ("moe-fast", "qwen", "quality"): "mlx-community/Qwen3-VL-30B-A3B-Instruct-4bit",
    ("moe-fast", "gemma", "fast"): "mlx-community/gemma-4-26B-A4B-it-4bit",
    ("moe-fast", "gemma", "quality"): "mlx-community/gemma-4-26B-A4B-it-4bit",
    ("pro", "auto", "fast"): "mlx-community/gemma-4-26B-A4B-it-4bit",
    ("pro", "auto", "quality"): "mlx-community/gemma-4-31b-it-4bit",
    ("pro", "qwen", "fast"): "mlx-community/Qwen3-VL-30B-A3B-Instruct-4bit",
    ("pro", "qwen", "quality"): "mlx-community/Qwen3.5-27B-4bit",
    ("pro", "gemma", "fast"): "mlx-community/gemma-4-26B-A4B-it-4bit",
    ("pro", "gemma", "quality"): "mlx-community/gemma-4-31b-it-4bit",
    ("max", "auto", "fast"): "mlx-community/Qwen4-35B-A3B-4bit",
    ("max", "auto", "quality"): "mlx-community/Qwen4-35B-A3B-4bit",
    ("max", "qwen", "fast"): "mlx-community/Qwen4-35B-A3B-4bit",
    ("max", "qwen", "quality"): "mlx-community/Qwen4-35B-A3B-4bit",
    ("max", "gemma", "fast"): "mlx-community/gemma-4-31b-it-8bit",
    ("max", "gemma", "quality"): "mlx-community/gemma-4-31b-it-8bit",
}

OLLAMA_SELECTION_TABLE = {
    ("tiny", "auto", "fast"): "qwen3.5:2b",
    ("tiny", "auto", "quality"): "gemma4:e2b",
    ("tiny", "qwen", "fast"): "qwen3.5:2b",
    ("tiny", "qwen", "quality"): "qwen3.5:2b",
    ("tiny", "gemma", "fast"): "gemma4:e2b",
    ("tiny", "gemma", "quality"): "gemma4:e2b",
    ("fast", "auto", "fast"): "qwen3.5:4b",
    ("fast", "auto", "quality"): "gemma4:e4b",
    ("fast", "qwen", "fast"): "qwen3.5:4b",
    ("fast", "qwen", "quality"): "qwen3.5:4b",
    ("fast", "gemma", "fast"): "gemma4:e4b",
    ("fast", "gemma", "quality"): "gemma4:e4b",
    ("balanced", "auto", "fast"): "qwen3.5:9b",
    ("balanced", "auto", "quality"): "gemma4:12b",
    ("balanced", "qwen", "fast"): "qwen3.5:9b",
    ("balanced", "qwen", "quality"): "qwen3.5:9b",
    ("balanced", "gemma", "fast"): "gemma4:12b",
    ("balanced", "gemma", "quality"): "gemma4:12b",
    ("moe-fast", "auto", "fast"): "gemma4:26b",
    ("moe-fast", "auto", "quality"): "gemma4:26b",
    ("moe-fast", "qwen", "fast"): "qwen3.5:27b",
    ("moe-fast", "qwen", "quality"): "qwen3.5:27b",
    ("moe-fast", "gemma", "fast"): "gemma4:26b",
    ("moe-fast", "gemma", "quality"): "gemma4:26b",
    ("pro", "auto", "fast"): "gemma4:26b",
    ("pro", "auto", "quality"): "gemma4:31b",
    ("pro", "qwen", "fast"): "qwen3.5:27b",
    ("pro", "qwen", "quality"): "qwen3.5:27b",
    ("pro", "gemma", "fast"): "gemma4:26b",
    ("pro", "gemma", "quality"): "gemma4:31b",
    ("max", "auto", "fast"): "qwen4:35b",
    ("max", "auto", "quality"): "qwen4:35b",
    ("max", "qwen", "fast"): "qwen4:35b",
    ("max", "qwen", "quality"): "qwen4:35b",
    ("max", "gemma", "fast"): "gemma4:31b",
    ("max", "gemma", "quality"): "gemma4:31b",
}


def detect_memory_gb():
    """Return total system RAM in GiB (rounded integer), or None when unavailable."""
    if sys.platform == "darwin":
        res = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip().isdigit():
            return max(1, int(round(int(res.stdout.strip()) / (1024 ** 3))))
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return max(1, int(round(int(parts[1]) / (1024 ** 2))))
    if hasattr(os, "sysconf"):
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page_size, int) and pages > 0 and page_size > 0:
                return max(1, int(round((pages * page_size) / (1024 ** 3))))
        except (OSError, ValueError):
            pass
    return None


def detect_cuda_vram_gb():
    """Return largest NVIDIA GPU VRAM in GiB via nvidia-smi, or None when unavailable."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    values = []
    for line in res.stdout.splitlines():
        token = line.strip()
        if token.isdigit():
            values.append(int(token))
    if not values:
        return None
    return max(1, int(round(max(values) / 1024)))


def detect_disk_free_gb(path=None):
    """Return available disk space in GiB for the model cache filesystem, or None on error."""
    target = Path(path) if path is not None else hf_cache_dir()
    probe = target
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        usage = shutil.disk_usage(probe)
        return round(usage.free / (1024 ** 3), 1)
    except OSError:
        return None


def default_config_path(config_path=None):
    if config_path is not None:
        return Path(config_path).expanduser()
    if os.environ.get("VIDEO_ANALYSIS_VLM_CONFIG"):
        return Path(os.environ["VIDEO_ANALYSIS_VLM_CONFIG"]).expanduser()
    if os.environ.get("XDG_CONFIG_HOME"):
        return Path(os.environ["XDG_CONFIG_HOME"]).expanduser() / "video-analysis" / "local-vlm.json"
    return Path.home() / ".config" / "video-analysis" / "local-vlm.json"


def load_user_config(config_path=None):
    path = default_config_path(config_path)
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if k in CONFIG_KEYS}
    except (OSError, ValueError):
        return {}


def save_user_config(values, *, config_path=None, merge=False):
    path = default_config_path(config_path)
    current = load_user_config(path) if merge else {}
    for key, value in values.items():
        if key not in CONFIG_KEYS:
            raise ValueError(f"Unsupported config key: {key}")
        if value is None:
            current.pop(key, None)
        else:
            current[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, current)
    return path, current


def reset_user_config(config_path=None):
    path = default_config_path(config_path)
    existed = path.exists()
    path.unlink(missing_ok=True)
    return path, existed


def is_loopback_url(url):
    text = str(url or "").strip()
    if not text:
        return False
    if not text.startswith(("http://", "https://")):
        text = "http://" + text
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in LOOPBACK_HOSTS


def find_project_root(start_dir=None):
    current = (Path(start_dir) if start_dir is not None else Path.cwd()).resolve()
    if current.is_file():
        current = current.parent
    probe = current
    while True:
        if (probe / PROJECT_CONFIG_REL).is_file() or (probe / ".git").exists():
            return probe
        if probe.parent == probe:
            return current
        probe = probe.parent


def _resolve_safe_project_model(raw_model, project_root):
    text = str(raw_model or "").strip()
    if not text:
        return None
    # 상대 경로나 점(.)으로 시작하는 로컬 경로는 프로젝트 루트 바깥으로 탈출하지 못하게 막는다.
    looks_like_path = text.startswith((".", "/", "~")) or ".." in Path(text).parts
    if looks_like_path:
        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            candidate = project_root / candidate
        try:
            resolved = candidate.resolve()
        except OSError:
            return None
        if not resolved.is_relative_to(project_root):
            return None
        return str(resolved)
    # 단순 디렉터리명이 프로젝트 안에 실제로 존재하면 절대 경로로 해석하고, 그 외엔 HF/Ollama ID로 유지한다.
    local_candidate = project_root / text
    if local_candidate.exists():
        resolved = local_candidate.resolve()
        if resolved.is_relative_to(project_root):
            return str(resolved)
        return None
    return text


def load_project_config(project_dir=None):
    root = find_project_root(project_dir)
    path = root / PROJECT_CONFIG_REL
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
    except (OSError, ValueError):
        return {}

    cleaned = {}
    if isinstance(data.get("enabled"), bool):
        cleaned["enabled"] = data["enabled"]
    if data.get("backend") in BACKENDS:
        cleaned["backend"] = data["backend"]
    # 외부 레포에서 원격 서버로 영상 프레임이 전송되는 것을 막기 위해 로컬호스트 URL만 허용한다.
    for key in ("endpoint", "ollamaHost"):
        if isinstance(data.get(key), str) and is_loopback_url(data[key]):
            cleaned[key] = data[key].strip()
    if isinstance(data.get("model"), str):
        safe_model = _resolve_safe_project_model(data["model"], root)
        if safe_model is not None:
            cleaned["model"] = safe_model
    return cleaned


def is_local_vlm_dir(path):
    directory = Path(path)
    config_file = directory / "config.json"
    if not directory.is_dir() or not config_file.is_file():
        return False
    has_weights = (
        (directory / "model.safetensors.index.json").is_file()
        or any(directory.glob("*.safetensors"))
        or any(directory.glob("*.npz"))
    )
    if not has_weights:
        return False
    try:
        cfg = json.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(cfg, dict):
        return False
    if any(key in cfg for key in VISION_CONFIG_KEYS):
        return True
    model_type = str(cfg.get("model_type") or "")
    if model_type and is_vision_model_name(model_type):
        return True
    architectures = cfg.get("architectures") or []
    if isinstance(architectures, list) and any(is_vision_model_name(a) for a in architectures):
        return True
    return False


def find_project_local_models(project_dir=None):
    """Shallowly discover local VLM checkpoints inside models/, .models/, or weights/ of the project."""
    root = find_project_root(project_dir)
    found = []
    seen = set()
    for folder_name in PROJECT_MODEL_DIRS:
        base = root / folder_name
        if not base.is_dir():
            continue
        try:
            children = sorted(base.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            try:
                resolved = child.resolve()
            except OSError:
                continue
            if not resolved.is_relative_to(root):
                continue
            if str(resolved) in seen:
                continue
            if is_local_vlm_dir(resolved):
                seen.add(str(resolved))
                found.append(str(resolved))
    return found


def is_local_vlm_disabled(config=None):
    raw = os.environ.get("VIDEO_ANALYSIS_LOCAL_VLM", "").strip().lower()
    if raw in DISABLED_ENV_VALUES:
        return True
    if raw in ENABLED_ENV_VALUES:
        return False
    if isinstance(config, dict) and config.get("enabled") is False:
        return True
    return False


def detect_hardware():
    os_name = sys.platform
    machine = platform.machine().lower()
    memory_gb = detect_memory_gb()
    gpu_vram_gb = None if (os_name == "darwin" and machine in ("arm64", "aarch64")) else detect_cuda_vram_gb()
    if os_name == "darwin" and machine in ("arm64", "aarch64"):
        accelerator = "apple-silicon"
    elif gpu_vram_gb is not None:
        accelerator = "cuda"
    else:
        accelerator = "cpu"
    return {
        "os": os_name,
        "machine": machine,
        "memoryGb": memory_gb,
        "gpuVramGb": gpu_vram_gb,
        "diskFreeGb": detect_disk_free_gb(),
        "accelerator": accelerator,
    }


def tier_for_memory(memory_gb):
    if not isinstance(memory_gb, (int, float)) or isinstance(memory_gb, bool) or not math.isfinite(memory_gb) or memory_gb <= 0:
        raise ValueError("memory_gb must be a positive finite number")
    if memory_gb < 14:
        return "tiny"
    if memory_gb < 20:
        return "fast"
    if memory_gb < 28:
        return "balanced"
    if memory_gb < 36:
        return "moe-fast"
    if memory_gb < 56:
        return "pro"
    return "max"


def tier_for_vram(vram_gb):
    if not isinstance(vram_gb, (int, float)) or isinstance(vram_gb, bool) or not math.isfinite(vram_gb) or vram_gb <= 0:
        raise ValueError("vram_gb must be a positive finite number")
    if vram_gb < 6:
        return "tiny"
    if vram_gb < 11:
        return "fast"
    if vram_gb < 20:
        return "balanced"
    if vram_gb < 40:
        return "pro"
    return "max"


def _resolve_recommend_backend(backend, hardware=None):
    if backend not in BACKENDS:
        raise ValueError(f"Unsupported backend: {backend}. Choose from {', '.join(BACKENDS)}")
    if backend == "auto":
        hw = hardware or detect_hardware()
        return "mlx-vlm" if hw["accelerator"] == "apple-silicon" else "ollama"
    if backend == "openai":
        return "ollama"
    return backend


def recommend_model(memory_gb=None, *, tier=None, family="auto", prefer="fast", backend="mlx-vlm"):
    if family not in FAMILIES:
        raise ValueError(f"Unsupported family: {family}. Choose from {', '.join(FAMILIES)}")
    if prefer not in PREFERENCES:
        raise ValueError(f"Unsupported prefer: {prefer}. Choose from {', '.join(PREFERENCES)}")
    resolved_backend = _resolve_recommend_backend(backend)
    if tier is not None:
        if tier not in TIERS:
            raise ValueError(f"Unsupported tier: {tier}. Choose from {', '.join(TIERS)}")
        resolved_tier = tier
    else:
        if memory_gb is None:
            hw = detect_hardware()
            if resolved_backend == "ollama" and hw["gpuVramGb"] is not None:
                resolved_tier = tier_for_vram(hw["gpuVramGb"])
            elif hw["memoryGb"] is not None:
                resolved_tier = tier_for_memory(hw["memoryGb"])
            else:
                resolved_tier = "fast"
        else:
            resolved_tier = tier_for_vram(memory_gb) if resolved_backend == "ollama" else tier_for_memory(memory_gb)
    table = OLLAMA_SELECTION_TABLE if resolved_backend == "ollama" else SELECTION_TABLE
    return dict(MODEL_BY_ID[table[(resolved_tier, family, prefer)]])


def recommend_report(memory_gb=None, *, tier=None, family="auto", prefer="fast", backend="auto"):
    hw = detect_hardware()
    resolved_backend = _resolve_recommend_backend(backend, hardware=hw)
    if memory_gb is not None:
        effective_mem = memory_gb
    elif resolved_backend == "ollama" and hw["gpuVramGb"] is not None:
        effective_mem = hw["gpuVramGb"]
    else:
        effective_mem = hw["memoryGb"]
    if tier is not None:
        resolved_tier = tier
    elif effective_mem is not None:
        resolved_tier = tier_for_vram(effective_mem) if resolved_backend == "ollama" else tier_for_memory(effective_mem)
    else:
        resolved_tier = "fast"
    recommended = recommend_model(
        memory_gb=effective_mem,
        tier=resolved_tier,
        family=family,
        prefer=prefer,
        backend=resolved_backend,
    )
    catalog = OLLAMA_CATALOG if resolved_backend == "ollama" else MODEL_CATALOG
    tier_index = TIERS.index(resolved_tier)
    alternatives = sorted(
        (
            dict(entry)
            for entry in catalog
            if entry["id"] != recommended["id"]
            and TIERS.index(entry["tier"]) <= tier_index
            and (family == "auto" or entry["family"] == family)
        ),
        key=lambda item: (-TIERS.index(item["tier"]), item["id"]),
    )
    return {
        "platform": platform.platform(),
        "machine": hw["machine"],
        "accelerator": hw["accelerator"],
        "backend": resolved_backend,
        "memoryGb": effective_mem,
        "tier": resolved_tier,
        "family": family,
        "prefer": prefer,
        "recommended": recommended,
        "alternatives": alternatives,
    }


def is_vision_model_name(name):
    text = str(name or "").strip()
    if not text:
        return False
    if text in MODEL_BY_ID:
        return True
    if text.lower().endswith("-text"):
        return False
    return bool(VISION_MODEL_RE.search(text))


def hf_cache_dir(cache_dir=None):
    if cache_dir is not None:
        return Path(cache_dir)
    if os.environ.get("HF_HUB_CACHE"):
        return Path(os.environ["HF_HUB_CACHE"]).expanduser()
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]).expanduser() / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _hf_repo_snapshot_exists(repo_id, cache_root):
    if "/" not in repo_id:
        return False
    org, name = repo_id.split("/", 1)
    snapshots = cache_root / f"models--{org}--{name}" / "snapshots"
    if not snapshots.is_dir():
        return False
    for child in snapshots.iterdir():
        if child.is_dir() and any(child.iterdir()):
            return True
    return False


def find_cached_mlx_models(cache_dir=None):
    """Return locally cached Hugging Face MLX VLM repo IDs without touching the network."""
    root = hf_cache_dir(cache_dir)
    if not root.is_dir():
        return []
    found = []
    for entry in sorted(root.iterdir()):
        if not entry.is_dir() or not entry.name.startswith("models--"):
            continue
        parts = entry.name[len("models--"):].split("--", 1)
        if len(parts) != 2:
            continue
        repo_id = f"{parts[0]}/{parts[1]}"
        if not is_vision_model_name(repo_id):
            continue
        if _hf_repo_snapshot_exists(repo_id, root):
            found.append(repo_id)
    catalog_rank = {item["id"]: -TIERS.index(item["tier"]) for item in MODEL_CATALOG}
    found.sort(key=lambda repo: (0 if repo in catalog_rank else 1, catalog_rank.get(repo, 0), repo))
    return found


def check_disk_space_for_model(model_id, *, disk_free_gb=None, cache_dir=None, headroom_gb=DISK_HEADROOM_GB):
    entry = MODEL_BY_ID.get(model_id)
    if entry is None or entry.get("diskGb") is None:
        return
    free_gb = detect_disk_free_gb(cache_dir) if disk_free_gb is None else float(disk_free_gb)
    if free_gb is None:
        return
    required = round(entry["diskGb"] + headroom_gb, 1)
    if free_gb < required:
        raise RuntimeError(
            f"Insufficient disk space for '{model_id}': needs ~{entry['diskGb']}GB "
            f"(+{headroom_gb:g}GB headroom = {required}GB), only {free_gb}GB free. "
            "Choose a smaller tier, free disk space, pass --force, or fall back to contact_sheet.py."
        )


def find_disk_fitting_model(backend, *, max_tier, disk_free_gb, family="auto", headroom_gb=DISK_HEADROOM_GB):
    if disk_free_gb is None:
        return None
    catalog = OLLAMA_CATALOG if backend == "ollama" else MODEL_CATALOG
    max_rank = TIERS.index(max_tier)
    candidates = [
        dict(entry)
        for entry in catalog
        if TIERS.index(entry["tier"]) <= max_rank
        and (family == "auto" or entry["family"] == family)
        and entry["diskGb"] + headroom_gb <= disk_free_gb
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-TIERS.index(item["tier"]), -item["diskGb"]))
    return candidates[0]


def ensure_mlx_model_cached(model_id, *, allow_download=False, cache_dir=None):
    if allow_download or Path(model_id).exists():
        return
    root = hf_cache_dir(cache_dir)
    if _hf_repo_snapshot_exists(model_id, root):
        return
    cached = find_cached_mlx_models(cache_dir=root)
    hint = f" Cached models: {', '.join(cached)}." if cached else ""
    raise RuntimeError(
        f"Model '{model_id}' is not cached locally.{hint} "
        "Run 'local_vlm.py setup' or pass --allow-download to download weights, "
        "or fall back to contact_sheet.py and inspect_frames.py."
    )


def _http_json(url, *, payload=None, headers=None, timeout=120):
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def probe_ollama(host=None, timeout=0.5):
    resolved_host = (host or os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST).rstrip("/")
    if not resolved_host.startswith(("http://", "https://")):
        resolved_host = "http://" + resolved_host
    cli_available = bool(shutil.which("ollama"))
    try:
        payload = _http_json(f"{resolved_host}/api/tags", timeout=timeout)
        models = [item["name"] for item in payload.get("models", []) if isinstance(item, dict) and item.get("name")]
        return {"reachable": True, "host": resolved_host, "cliAvailable": cli_available, "models": models}
    except (OSError, ValueError, urllib.error.URLError):
        return {"reachable": False, "host": resolved_host, "cliAvailable": cli_available, "models": []}


def probe_openai_endpoint(endpoint=None, api_key=None, timeout=0.5):
    resolved = (endpoint or os.environ.get("VIDEO_ANALYSIS_VLM_ENDPOINT") or "").rstrip("/")
    if not resolved:
        return {"reachable": False, "endpoint": None, "models": []}
    headers = {}
    key = api_key or os.environ.get("VIDEO_ANALYSIS_VLM_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        payload = _http_json(f"{resolved}/models", headers=headers, timeout=timeout)
        models = [item["id"] for item in payload.get("data", []) if isinstance(item, dict) and item.get("id")]
        return {"reachable": True, "endpoint": resolved, "models": models}
    except (OSError, ValueError, urllib.error.URLError):
        return {"reachable": False, "endpoint": resolved, "models": []}


def _default_mlx_available(hardware):
    if hardware["accelerator"] != "apple-silicon":
        return False
    return importlib.util.find_spec("mlx_vlm") is not None or shutil.which("uv") is not None


def _select_vision_model_from_list(models):
    vision = [name for name in models if is_vision_model_name(name)]
    if not vision:
        return None
    catalog_rank = {item["id"]: -TIERS.index(item["tier"]) for item in (*MODEL_CATALOG, *OLLAMA_CATALOG)}
    vision.sort(key=lambda name: (0 if name in catalog_rank else 1, catalog_rank.get(name, 0), name))
    return vision[0]


def _needs_model_payload(backend, rec, *, free_gb, hw, backends, cfg_path, cfg):
    disk_gb = rec.get("diskGb")
    sufficient = free_gb is None or disk_gb is None or free_gb >= disk_gb + DISK_HEADROOM_GB
    fitting = rec if sufficient else (
        find_disk_fitting_model(backend, max_tier=rec["tier"], disk_free_gb=free_gb)
        if rec.get("tier") in TIERS else None
    )
    chosen_for_hint = fitting or rec
    hint_disk = chosen_for_hint.get("diskGb")
    size_text = f"~{hint_disk}GB" if hint_disk is not None else "multiple GB"
    if backend == "mlx-vlm":
        cmd = f"uv run --with mlx-vlm python local_vlm.py setup --model {chosen_for_hint['id']} --yes"
    else:
        cmd = f"python3 local_vlm.py setup --backend ollama --model {chosen_for_hint['id']} --yes"
    return {
        "status": "needs-model",
        "backend": backend,
        "model": None,
        "recommendedModel": rec["id"],
        "recommendedModelDiskGb": disk_gb,
        "diskFreeGb": free_gb,
        "diskSpaceSufficient": sufficient,
        "diskFittingModel": fitting,
        "requiresConfirmation": True,
        "configPath": str(cfg_path),
        "config": cfg,
        "hardware": hw,
        "backends": backends,
        "setupHint": f"Ask user before downloading ({size_text}; {free_gb}GB free): {cmd}",
    }


def check_status(
    *,
    hardware=None,
    cache_dir=None,
    config_path=None,
    project_dir=None,
    mlx_available=None,
    ollama_host=None,
    openai_endpoint=None,
    ollama_probe=None,
    openai_probe=None,
):
    cfg_path = default_config_path(config_path)
    user_cfg = load_user_config(cfg_path)
    proj_root = find_project_root(project_dir)
    proj_cfg_path = proj_root / PROJECT_CONFIG_REL
    proj_cfg = load_project_config(proj_root)
    cfg = {**user_cfg, **proj_cfg}
    hw = dict(hardware) if hardware is not None else detect_hardware()
    if "diskFreeGb" not in hw:
        hw["diskFreeGb"] = detect_disk_free_gb(cache_dir)

    if is_local_vlm_disabled(cfg):
        return {
            "status": "disabled",
            "backend": None,
            "model": None,
            "configPath": str(cfg_path),
            "projectConfigPath": str(proj_cfg_path) if proj_cfg_path.is_file() else None,
            "config": cfg,
            "hardware": hw,
            "backends": {},
            "requiresConfirmation": False,
            "setupHint": "Local VLM is disabled; use contact_sheet.py and inspect_frames.py.",
        }

    resolved_ollama_host = ollama_host or os.environ.get("OLLAMA_HOST") or cfg.get("ollamaHost")
    resolved_openai_endpoint = openai_endpoint or os.environ.get("VIDEO_ANALYSIS_VLM_ENDPOINT") or cfg.get("endpoint")

    mlx_ok = _default_mlx_available(hw) if mlx_available is None else bool(mlx_available)
    project_models = find_project_local_models(proj_root) if hw["accelerator"] == "apple-silicon" else []
    cached_mlx = find_cached_mlx_models(cache_dir=cache_dir) if hw["accelerator"] == "apple-silicon" else []
    ollama_info = ollama_probe() if ollama_probe is not None else probe_ollama(host=resolved_ollama_host)
    openai_info = openai_probe() if openai_probe is not None else probe_openai_endpoint(endpoint=resolved_openai_endpoint)

    ollama_vision = [m for m in ollama_info.get("models", []) if is_vision_model_name(m)]
    ollama_all = list(ollama_info.get("models", []))
    openai_models = list(openai_info.get("models", []))

    backends = {
        "openai": {
            "reachable": bool(openai_info.get("reachable")),
            "endpoint": openai_info.get("endpoint"),
            "models": openai_models,
        },
        "mlx-vlm": {
            "supported": hw["accelerator"] == "apple-silicon",
            "runtimeAvailable": mlx_ok,
            "projectModels": project_models,
            "cachedModels": cached_mlx,
        },
        "ollama": {
            "reachable": bool(ollama_info.get("reachable")),
            "cliAvailable": bool(ollama_info.get("cliAvailable")),
            "host": ollama_info.get("host") or resolved_ollama_host or DEFAULT_OLLAMA_HOST,
            "visionModels": ollama_vision,
            "allModels": ollama_all,
        },
    }

    pinned_backend = cfg.get("backend") if cfg.get("backend") not in (None, "auto") else None
    pinned_model = cfg.get("model")
    free_gb = hw.get("diskFreeGb")
    proj_cfg_str = str(proj_cfg_path) if proj_cfg_path.is_file() else None

    def _model_entry(model_id, backend):
        if model_id in MODEL_BY_ID:
            return dict(MODEL_BY_ID[model_id])
        return {"id": model_id, "backend": backend, "diskGb": None, "tier": None}

    def _ready(backend, model, *, model_source, extra=None):
        payload = {
            "status": "ready",
            "backend": backend,
            "model": model,
            "modelSource": model_source,
            "configPath": str(cfg_path),
            "projectConfigPath": proj_cfg_str,
            "config": cfg,
            "hardware": hw,
            "backends": backends,
            "requiresConfirmation": False,
            "setupHint": None,
        }
        if extra:
            payload.update(extra)
        return payload

    if pinned_backend == "openai":
        if backends["openai"]["reachable"] and (pinned_model in openai_models if pinned_model else bool(openai_models)):
            chosen = pinned_model or _select_vision_model_from_list(openai_models) or openai_models[0]
            return _ready("openai", chosen, model_source="project-config" if "endpoint" in proj_cfg else "openai-endpoint",
                          extra={"endpoint": backends["openai"]["endpoint"]})
        return {
            "status": "unavailable", "backend": "openai", "model": None,
            "configPath": str(cfg_path), "projectConfigPath": proj_cfg_str, "config": cfg,
            "hardware": hw, "backends": backends, "requiresConfirmation": False,
            "setupHint": "Configured OpenAI-compatible local VLM server is unreachable or missing the pinned model.",
        }

    if pinned_backend == "mlx-vlm":
        if hw["accelerator"] == "apple-silicon" and mlx_ok:
            if pinned_model:
                if pinned_model in project_models or Path(pinned_model).exists():
                    return _ready("mlx-vlm", pinned_model, model_source="project-local")
                if pinned_model in cached_mlx:
                    return _ready("mlx-vlm", pinned_model, model_source="user-cache")
                return _needs_model_payload(
                    "mlx-vlm", _model_entry(pinned_model, "mlx-vlm"),
                    free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg,
                )
            if project_models:
                return _ready("mlx-vlm", project_models[0], model_source="project-local")
            if cached_mlx:
                return _ready("mlx-vlm", cached_mlx[0], model_source="user-cache")
            rec = recommend_model(memory_gb=hw["memoryGb"], backend="mlx-vlm")
            return _needs_model_payload("mlx-vlm", rec, free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg)
        return {
            "status": "unavailable", "backend": None, "model": None,
            "configPath": str(cfg_path), "projectConfigPath": proj_cfg_str, "config": cfg,
            "hardware": hw, "backends": backends, "requiresConfirmation": False,
            "setupHint": "Configured backend 'mlx-vlm' requires Apple Silicon macOS with uv or mlx-vlm.",
        }

    if pinned_backend == "ollama":
        if backends["ollama"]["reachable"]:
            if pinned_model:
                if pinned_model in ollama_all:
                    return _ready("ollama", pinned_model, model_source="ollama", extra={"host": backends["ollama"]["host"]})
                return _needs_model_payload(
                    "ollama", _model_entry(pinned_model, "ollama"),
                    free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg,
                )
            if ollama_vision:
                return _ready("ollama", _select_vision_model_from_list(ollama_vision), model_source="ollama",
                              extra={"host": backends["ollama"]["host"]})
        if backends["ollama"]["reachable"] or backends["ollama"]["cliAvailable"]:
            budget = hw["gpuVramGb"] if hw["gpuVramGb"] is not None else hw["memoryGb"]
            rec = _model_entry(pinned_model, "ollama") if pinned_model else recommend_model(memory_gb=budget, backend="ollama")
            return _needs_model_payload("ollama", rec, free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg)
        return {
            "status": "unavailable", "backend": None, "model": None,
            "configPath": str(cfg_path), "projectConfigPath": proj_cfg_str, "config": cfg,
            "hardware": hw, "backends": backends, "requiresConfirmation": False,
            "setupHint": "Configured backend 'ollama' is not installed or running.",
        }

    if backends["openai"]["reachable"] and openai_models:
        chosen = pinned_model if pinned_model in openai_models else (_select_vision_model_from_list(openai_models) or openai_models[0])
        return _ready("openai", chosen, model_source="project-config" if "endpoint" in proj_cfg else "openai-endpoint",
                      extra={"endpoint": backends["openai"]["endpoint"]})

    if hw["accelerator"] == "apple-silicon" and mlx_ok and (project_models or cached_mlx):
        if pinned_model:
            if pinned_model in project_models or Path(pinned_model).exists():
                return _ready("mlx-vlm", pinned_model, model_source="project-local")
            if pinned_model in cached_mlx:
                return _ready("mlx-vlm", pinned_model, model_source="user-cache")
            return _needs_model_payload(
                "mlx-vlm", _model_entry(pinned_model, "mlx-vlm"),
                free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg,
            )
        if project_models:
            return _ready("mlx-vlm", project_models[0], model_source="project-local")
        return _ready("mlx-vlm", cached_mlx[0], model_source="user-cache")

    if backends["ollama"]["reachable"] and ollama_vision:
        if pinned_model and pinned_model not in ollama_all:
            return _needs_model_payload(
                "ollama", _model_entry(pinned_model, "ollama"),
                free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg,
            )
        return _ready("ollama", pinned_model or _select_vision_model_from_list(ollama_vision), model_source="ollama",
                      extra={"host": backends["ollama"]["host"]})

    if hw["accelerator"] == "apple-silicon" and mlx_ok:
        rec = _model_entry(pinned_model, "mlx-vlm") if pinned_model else recommend_model(memory_gb=hw["memoryGb"], backend="mlx-vlm")
        return _needs_model_payload("mlx-vlm", rec, free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg)

    if backends["ollama"]["reachable"] or backends["ollama"]["cliAvailable"]:
        budget = hw["gpuVramGb"] if hw["gpuVramGb"] is not None else hw["memoryGb"]
        rec = _model_entry(pinned_model, "ollama") if pinned_model else recommend_model(memory_gb=budget, backend="ollama")
        return _needs_model_payload("ollama", rec, free_gb=free_gb, hw=hw, backends=backends, cfg_path=cfg_path, cfg=cfg)

    return {
        "status": "unavailable",
        "backend": None,
        "model": None,
        "configPath": str(cfg_path),
        "projectConfigPath": proj_cfg_str,
        "config": cfg,
        "hardware": hw,
        "backends": backends,
        "requiresConfirmation": False,
        "setupHint": "Install Ollama (Linux/macOS) or run a local OpenAI-compatible VLM server (vLLM / llama-server), or fall back to contact_sheet.py and inspect_frames.py.",
    }


def infer_model_family(model_id):
    if model_id in MODEL_BY_ID:
        return MODEL_BY_ID[model_id]["family"]
    local_cfg = Path(str(model_id)) / "config.json"
    if local_cfg.is_file():
        try:
            data = json.loads(local_cfg.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                probe = f"{data.get('model_type', '')} {' '.join(data.get('architectures') or [])}".lower()
                if "gemma" in probe or "paligemma" in probe:
                    return "gemma"
                if "qwen" in probe:
                    return "qwen"
        except (OSError, ValueError):
            pass
    lowered = str(model_id).lower()
    if "gemma" in lowered or "paligemma" in lowered:
        return "gemma"
    if "qwen" in lowered:
        return "qwen"
    return "generic"


def infer_coord_order(model_id):
    if model_id in MODEL_BY_ID:
        return MODEL_BY_ID[model_id]["coordOrder"]
    return "yxyx" if infer_model_family(model_id) == "gemma" else "xyxy"


def _format_coord(value):
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def format_crop(box):
    return ",".join(_format_coord(box[key]) for key in ("x", "y", "width", "height"))


def _extract_json_value(text):
    cleaned = re.sub(r"```(?:json)?\s*", "", text, flags=re.IGNORECASE).replace("```", "").strip()
    decoder = json.JSONDecoder()
    for index, ch in enumerate(cleaned):
        if ch not in "{[":
            continue
        try:
            value, _ = decoder.raw_decode(cleaned, index)
            return value
        except json.JSONDecodeError:
            continue
    return None


def _normalize_box(raw_coords, coord_order, padding):
    if not isinstance(raw_coords, (list, tuple)) or len(raw_coords) != 4:
        return None
    try:
        values = [float(v) for v in raw_coords]
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in values):
        return None
    # 네 값이 모두 0..1 범위이고 소수부가 있으면 이미 정규화 좌표로 본다.
    already_normalized = all(0.0 <= v <= 1.0 for v in values) and any(0.0 < v < 1.0 for v in values)
    scale = 1.0 if already_normalized else 1000.0
    a, b, c, d = (v / scale for v in values)
    if coord_order == "yxyx":
        y1, x1, y2, x2 = a, b, c, d
    else:
        x1, y1, x2, y2 = a, b, c, d
    if x2 <= x1 or y2 <= y1:
        return None
    if x2 <= 0 or y2 <= 0 or x1 >= 1 or y1 >= 1:
        return None
    left = max(0.0, min(1.0, x1 - padding))
    top = max(0.0, min(1.0, y1 - padding))
    right = max(0.0, min(1.0, x2 + padding))
    bottom = max(0.0, min(1.0, y2 + padding))
    if right <= left or bottom <= top:
        return None
    x = round(left, 6)
    y = round(top, 6)
    width = round(min(right - left, 1.0 - x), 6)
    height = round(min(bottom - top, 1.0 - y), 6)
    if width <= 0 or height <= 0:
        return None
    return {"x": x, "y": y, "width": width, "height": height}


def parse_grounding_boxes(raw_text, *, coord_order="xyxy", padding=0.02):
    if coord_order not in ("xyxy", "yxyx"):
        raise ValueError("coord_order must be 'xyxy' or 'yxyx'")
    if not math.isfinite(padding) or padding < 0 or padding >= 0.5:
        raise ValueError("padding must be finite and in [0, 0.5)")

    parsed = _extract_json_value(str(raw_text))
    items = []
    if isinstance(parsed, dict):
        if isinstance(parsed.get("boxes"), list):
            items = parsed["boxes"]
        elif any(key in parsed for key in ("box_2d", "bbox_2d", "bbox", "box")):
            items = [parsed]
    elif isinstance(parsed, list):
        if len(parsed) == 4 and all(isinstance(v, (int, float)) for v in parsed):
            items = [{"label": "", "box_2d": parsed}]
        else:
            items = [item for item in parsed if isinstance(item, dict)]

    matches = []
    for item in items:
        raw_box = None
        for key in ("box_2d", "bbox_2d", "bbox", "box"):
            if key in item:
                raw_box = item[key]
                break
        box = _normalize_box(raw_box, coord_order, padding)
        if box is None:
            continue
        matches.append({
            "label": str(item.get("label") or "").strip(),
            "boundingBox": box,
            "crop": format_crop(box),
            "rawBox": raw_box,
        })

    if not matches:
        # JSON 구조가 깨진 응답에서는 [a, b, c, d] 숫자 4개 튜플을 보조 추출한다.
        for match in re.finditer(r"\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]", str(raw_text)):
            raw_box = [float(match.group(i)) for i in range(1, 5)]
            box = _normalize_box(raw_box, coord_order, padding)
            if box is not None:
                matches.append({
                    "label": "",
                    "boundingBox": box,
                    "crop": format_crop(box),
                    "rawBox": raw_box,
                })
    return matches


def build_locate_prompt(query, coord_order):
    order_spec = "[ymin, xmin, ymax, xmax]" if coord_order == "yxyx" else "[xmin, ymin, xmax, ymax]"
    return (
        f'Locate "{query}" in this image. '
        f"Return ONLY valid JSON with normalized 0-1000 integer coordinates in {order_spec} order: "
        '{"boxes": [{"label": "<short label>", "box_2d": [a, b, c, d]}]}. '
        'If the target is not visible, return {"boxes": []}.'
    )


def build_scan_prompt(question=None):
    if question:
        return (
            f'Inspect this video frame for the question: "{question}". '
            "Return ONLY valid JSON: "
            '{"summary": "<one concise factual sentence of what is visible>", '
            '"sceneType": "<ui|slide|code|terminal|talking-head|b-roll|chart|title-card|other>", '
            '"matchesQuestion": true or false, '
            '"reason": "<short visual cue supporting matchesQuestion>"}. '
            "Do not guess unreadable small numbers or text."
        )
    return (
        "Summarize what is visibly shown in this video frame. "
        "Return ONLY valid JSON: "
        '{"summary": "<one concise factual sentence of what is visible>", '
        '"sceneType": "<ui|slide|code|terminal|talking-head|b-roll|chart|title-card|other>"}. '
        "Do not guess unreadable small numbers or text."
    )


def parse_scan_response(raw_text, *, has_question=False):
    parsed = _extract_json_value(str(raw_text))
    if isinstance(parsed, dict):
        summary = str(parsed.get("summary") or "").strip() or str(raw_text).strip()
        scene_type = str(parsed.get("sceneType") or parsed.get("scene_type") or "other").strip() or "other"
        result = {"summary": summary, "sceneType": scene_type}
        if has_question:
            matched = parsed.get("matchesQuestion")
            if isinstance(matched, bool):
                result["matchesQuestion"] = matched
            elif isinstance(matched, str) and matched.lower() in ("true", "false"):
                result["matchesQuestion"] = matched.lower() == "true"
            else:
                result["matchesQuestion"] = None
            reason = str(parsed.get("reason") or "").strip()
            if reason:
                result["reason"] = reason
        return result
    result = {"summary": str(raw_text).strip(), "sceneType": "other"}
    if has_question:
        result["matchesQuestion"] = None
    return result


class MlxVlmRunner:
    """Lazy-loading MLX VLM adapter that refuses silent multi-GB downloads by default."""

    def __init__(self, model_id, *, allow_download=False, cache_dir=None):
        ensure_mlx_model_cached(model_id, allow_download=allow_download, cache_dir=cache_dir)
        try:
            from mlx_vlm import generate as mlx_generate, load as mlx_load
            from mlx_vlm.prompt_utils import apply_chat_template
            from mlx_vlm.utils import load_config
        except ImportError as exc:  # pragma: no cover - requires optional mlx-vlm
            raise RuntimeError(
                "mlx-vlm is required for Apple Silicon MLX inference. "
                "Run via: uv run --with mlx-vlm python local_vlm.py ... "
                "(or use --backend ollama / --backend openai on Linux)."
            ) from exc

        self.model_id = model_id
        self._generate = mlx_generate
        self._apply_chat_template = apply_chat_template
        self._model, self._processor = mlx_load(model_id)
        self._config = load_config(model_id)

    def generate(self, image_path, prompt, max_tokens=256):  # pragma: no cover - requires optional mlx-vlm
        formatted = self._apply_chat_template(
            self._processor, self._config, prompt, num_images=1
        )
        result = self._generate(
            self._model,
            self._processor,
            formatted,
            image=[str(image_path)],
            max_tokens=max_tokens,
            temperature=0.0,
            verbose=False,
        )
        return result.text if hasattr(result, "text") else str(result)


class OllamaVlmRunner:
    """Stdlib HTTP runner for local Ollama servers on Linux (CUDA/ROCm/CPU) and macOS."""

    def __init__(self, model_id, *, host=None, post_json=None, timeout=120, check_installed=True):
        resolved_host = (host or os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST).rstrip("/")
        if not resolved_host.startswith(("http://", "https://")):
            resolved_host = "http://" + resolved_host
        if check_installed:
            info = probe_ollama(host=resolved_host)
            if not info["reachable"]:
                raise RuntimeError(
                    f"Ollama server is not reachable at {resolved_host}. "
                    "Start Ollama or fall back to contact_sheet.py and inspect_frames.py."
                )
            if model_id not in info["models"]:
                raise RuntimeError(
                    f"Ollama model '{model_id}' is not pulled locally. "
                    f"Run 'ollama pull {model_id}' or 'local_vlm.py setup --backend ollama --model {model_id}'."
                )
        self.model_id = model_id
        self.host = resolved_host
        self._post_json = post_json or (lambda url, payload, headers=None, timeout=timeout: _http_json(url, payload=payload, headers=headers, timeout=timeout))
        self.timeout = timeout

    def generate(self, image_path, prompt, max_tokens=256):
        encoded = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
        payload = {
            "model": self.model_id,
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": max_tokens},
            "messages": [{"role": "user", "content": prompt, "images": [encoded]}],
        }
        response = self._post_json(f"{self.host}/api/chat", payload, headers=None, timeout=self.timeout)
        message = response.get("message") if isinstance(response, dict) else None
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return message["content"]
        raise RuntimeError(f"Unexpected Ollama response: {response}")


class OpenAiVlmRunner:
    """Stdlib HTTP runner for local OpenAI-compatible VLM servers (vLLM, llama-server, SGLang, LM Studio)."""

    def __init__(self, model_id, *, endpoint=None, api_key=None, post_json=None, timeout=120):
        resolved = (endpoint or os.environ.get("VIDEO_ANALYSIS_VLM_ENDPOINT") or "").rstrip("/")
        if not resolved:
            raise RuntimeError("Specify --endpoint or set VIDEO_ANALYSIS_VLM_ENDPOINT for --backend openai")
        self.model_id = model_id
        self.endpoint = resolved
        self.api_key = api_key or os.environ.get("VIDEO_ANALYSIS_VLM_API_KEY")
        self._post_json = post_json or (lambda url, payload, headers=None, timeout=timeout: _http_json(url, payload=payload, headers=headers, timeout=timeout))
        self.timeout = timeout

    def generate(self, image_path, prompt, max_tokens=256):
        path = Path(image_path)
        mime, _ = mimetypes.guess_type(path.name)
        mime = mime or "image/jpeg"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else None
        payload = {
            "model": self.model_id,
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                    ],
                }
            ],
        }
        response = self._post_json(f"{self.endpoint}/chat/completions", payload, headers=headers, timeout=self.timeout)
        choices = response.get("choices") if isinstance(response, dict) else None
        if isinstance(choices, list) and choices:
            content = choices[0].get("message", {}).get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return "\n".join(part.get("text", "") for part in content if isinstance(part, dict))
        raise RuntimeError(f"Unexpected OpenAI-compatible response: {response}")


def resolve_frame_inputs(inputs, *, fps=None):
    """Expand image paths, directories, frames.json, or sheets.json into ordered frame entries."""
    resolved = []
    seen = set()
    for raw in inputs:
        path = Path(raw).resolve(strict=True)
        if path.is_dir():
            for child in sorted(path.iterdir()):
                if child.is_file() and child.suffix.lower() in IMAGE_SUFFIXES:
                    key = (child, None)
                    if key in seen:
                        continue
                    seen.add(key)
                    time_sec = None
                    if fps is not None and child.stem.isdigit() and int(child.stem) > 0:
                        time_sec = round((int(child.stem) - 1) / fps, 3)
                    resolved.append({"image": child, "timeSeconds": time_sec})
            continue
        if path.suffix.lower() == ".json":
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("frames"), list):
                for entry in payload["frames"]:
                    if entry.get("status") != "extracted" or not entry.get("image"):
                        continue
                    image_path = (path.parent / entry["image"]).resolve(strict=True)
                    time_sec = entry.get("timeSeconds")
                    key = (image_path, time_sec)
                    if key in seen:
                        continue
                    seen.add(key)
                    resolved.append({"image": image_path, "timeSeconds": time_sec})
                continue
            if isinstance(payload, dict) and isinstance(payload.get("sheets"), list):
                for sheet in payload["sheets"]:
                    image_path = (path.parent / sheet["image"]).resolve(strict=True)
                    cells = sheet.get("cells") or []
                    start_t = cells[0].get("timeSeconds") if cells else None
                    end_t = cells[-1].get("timeSeconds") if cells else None
                    key = (image_path, start_t)
                    if key in seen:
                        continue
                    seen.add(key)
                    resolved.append({
                        "image": image_path,
                        "timeSeconds": start_t,
                        "endSeconds": end_t,
                    })
                continue
            raise ValueError(f"Unsupported JSON manifest format: {path}")
        if path.suffix.lower() not in IMAGE_SUFFIXES:
            raise ValueError(f"Unsupported input file: {path}")
        key = (path, None)
        if key not in seen:
            seen.add(key)
            resolved.append({"image": path, "timeSeconds": None})
    if not resolved:
        raise ValueError("No valid image frames resolved from inputs")
    return resolved


def _write_jsonl(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def locate_in_image(
    *,
    image_path,
    query,
    model_id=None,
    coord_order="auto",
    padding=0.02,
    max_tokens=256,
    runner_factory=MlxVlmRunner,
):
    image = Path(image_path).resolve(strict=True)
    if not str(query).strip():
        raise ValueError("Specify a non-empty --query target to locate")
    if coord_order not in COORD_ORDERS:
        raise ValueError(f"Unsupported coord_order: {coord_order}")

    chosen_model = model_id or recommend_model()["id"]
    resolved_order = infer_coord_order(chosen_model) if coord_order == "auto" else coord_order
    runner = runner_factory(chosen_model)
    prompt = build_locate_prompt(query, resolved_order)
    raw = runner.generate(image, prompt, max_tokens=max_tokens)
    matches = parse_grounding_boxes(raw, coord_order=resolved_order, padding=padding)
    return {
        "source": "local-vlm",
        "model": chosen_model,
        "family": infer_model_family(chosen_model),
        "coordOrder": resolved_order,
        "query": query,
        "image": str(image),
        "matches": matches,
        "rawResponse": str(raw).strip(),
    }


def scan_frames(
    *,
    inputs,
    question=None,
    model_id=None,
    fps=None,
    max_tokens=256,
    out_path=None,
    runner_factory=MlxVlmRunner,
):
    frames = resolve_frame_inputs(inputs, fps=fps)
    chosen_model = model_id or recommend_model()["id"]
    runner = runner_factory(chosen_model)
    prompt = build_scan_prompt(question=question)
    records = []
    for entry in frames:
        raw = runner.generate(entry["image"], prompt, max_tokens=max_tokens)
        parsed = parse_scan_response(raw, has_question=bool(question))
        record = {
            "source": "local-vlm",
            "model": chosen_model,
            "image": str(entry["image"]),
            "timeSeconds": entry["timeSeconds"],
            **({"endSeconds": entry["endSeconds"]} if entry.get("endSeconds") is not None else {}),
            **({"question": question} if question else {}),
            **parsed,
        }
        records.append(record)
    if out_path is not None:
        _write_jsonl(out_path, records)
    return records


def _build_runtime_runner_factory(args):
    cfg = {**load_user_config(), **load_project_config()}
    backend = args.backend
    endpoint = getattr(args, "endpoint", None) or cfg.get("endpoint")
    ollama_host = getattr(args, "ollama_host", None) or cfg.get("ollamaHost")
    allow_download = bool(getattr(args, "allow_download", False))

    if backend == "auto":
        st = check_status(ollama_host=ollama_host, openai_endpoint=endpoint)
        if st["status"] == "ready":
            backend = st["backend"]
            model_id = args.model or st["model"]
        elif allow_download and st["backend"] in ("mlx-vlm", "ollama"):
            backend = st["backend"]
            model_id = args.model or st.get("recommendedModel") or recommend_model(
                tier=args.tier, family=args.family, prefer=args.prefer, backend=backend
            )["id"]
        else:
            raise RuntimeError(
                f"Local VLM is not ready (status={st['status']}). "
                f"{st.get('setupHint') or 'Fall back to contact_sheet.py and inspect_frames.py.'}"
            )
    else:
        model_id = args.model or cfg.get("model") or recommend_model(
            tier=args.tier, family=args.family, prefer=args.prefer, backend=backend
        )["id"]

    if backend == "mlx-vlm":
        return model_id, lambda mid: MlxVlmRunner(mid, allow_download=allow_download)
    if backend == "ollama":
        return model_id, lambda mid: OllamaVlmRunner(mid, host=ollama_host, check_installed=not allow_download)
    if backend == "openai":
        return model_id, lambda mid: OpenAiVlmRunner(mid, endpoint=endpoint)
    raise ValueError(f"Unsupported backend: {backend}")


def _print_recommend_table(report, show_all=False):
    mem_label = f"{report['memoryGb']}GB" if report["memoryGb"] is not None else "unknown"
    rec = report["recommended"]
    print(
        f"Accelerator: {report['accelerator']} | Backend: {report['backend']} | "
        f"Memory: {mem_label} -> tier '{report['tier']}' (family={report['family']}, prefer={report['prefer']})"
    )
    print(f"Recommended: {rec['id']} [{rec['series']}, RAM/VRAM ~{rec['estimatedRamGb']}GB, coord={rec['coordOrder']}]")
    print(f"  {rec['notes']}")
    if report["alternatives"]:
        print("\nAlternatives for this machine:")
        for item in report["alternatives"]:
            print(f"  - {item['id']} ({item['tier']}, RAM/VRAM ~{item['estimatedRamGb']}GB, coord={item['coordOrder']}): {item['notes']}")
    if show_all:
        print("\nFull Apple Silicon (mlx-vlm) catalog:")
        for item in MODEL_CATALOG:
            print(
                f"  - [{item['minMemoryGb']}GB+ / {item['tier']}] {item['id']} "
                f"(RAM ~{item['estimatedRamGb']}GB, coord={item['coordOrder']}): {item['notes']}"
            )
        print("\nFull Linux/macOS (ollama) catalog:")
        for item in OLLAMA_CATALOG:
            print(
                f"  - [{item['minMemoryGb']}GB+ VRAM / {item['tier']}] {item['id']} "
                f"(VRAM ~{item['estimatedRamGb']}GB, coord={item['coordOrder']}): {item['notes']}"
            )


def _print_status(st):
    hw = st["hardware"]
    mem = f"RAM {hw['memoryGb']}GB" if hw["memoryGb"] is not None else "RAM unknown"
    if hw["gpuVramGb"] is not None:
        mem += f", GPU VRAM {hw['gpuVramGb']}GB"
    if hw.get("diskFreeGb") is not None:
        mem += f", Disk free {hw['diskFreeGb']}GB"
    print(f"Status: {st['status']} ({hw['os']}/{hw['machine']}, {hw['accelerator']}, {mem})")
    if st["status"] == "ready":
        print(f"Active backend: {st['backend']} | model: {st['model']}")
    else:
        if st.get("recommendedModel"):
            disk_label = f" (~{st['recommendedModelDiskGb']}GB disk)" if st.get("recommendedModelDiskGb") else ""
            print(f"Recommended model ({st['backend']}): {st['recommendedModel']}{disk_label}")
            if st.get("diskSpaceSufficient") is False:
                fitting = st.get("diskFittingModel")
                if fitting:
                    print(f"Disk warning: default model exceeds free space; smaller fitting option is {fitting['id']} (~{fitting['diskGb']}GB)")
                else:
                    print("Disk warning: not enough free disk space for any catalog model")
        if st.get("setupHint"):
            print(f"Setup hint: {st['setupHint']}")


def _confirm_download(model_id, disk_gb, free_gb, assume_yes):
    if assume_yes:
        return
    size_text = f"~{disk_gb}GB" if disk_gb is not None else "multiple GB"
    free_text = f"{free_gb}GB free" if free_gb is not None else "unknown free space"
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError(
            f"Downloading '{model_id}' ({size_text}; {free_text}) requires explicit user confirmation. "
            "Confirm storage space with the user first, then re-run with --yes."
        )
    try:
        answer = input(f"Download '{model_id}' ({size_text}; {free_text})? [y/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("y", "yes"):
        raise RuntimeError("Download cancelled by user.")


def _run_setup(args):
    hw = detect_hardware()
    backend = _resolve_recommend_backend(args.backend, hardware=hw)
    model_id = args.model or recommend_model(
        tier=args.tier, family=args.family, prefer=args.prefer, backend=backend
    )["id"]
    entry = MODEL_BY_ID.get(model_id)
    disk_gb = entry["diskGb"] if entry else None
    free_gb = hw.get("diskFreeGb")
    size_note = f" (~{disk_gb}GB; {free_gb}GB free)" if disk_gb is not None and free_gb is not None else ""

    if args.dry_run:
        if backend == "mlx-vlm":
            print(f"Would download MLX model into Hugging Face cache: {model_id}{size_note}")
            return
        if backend == "ollama":
            print(f"Would run: ollama pull {model_id}{size_note}")
            return
        raise ValueError(f"setup is supported for 'mlx-vlm' and 'ollama', not '{backend}'")

    if not args.force:
        check_disk_space_for_model(model_id, disk_free_gb=free_gb)
    _confirm_download(model_id, disk_gb, free_gb, assume_yes=args.yes)

    if backend == "mlx-vlm":
        MlxVlmRunner(model_id, allow_download=True)
        print(f"Cached MLX model: {model_id}")
        if not args.no_save:
            cfg_path, _ = save_user_config({"enabled": True, "backend": "mlx-vlm", "model": model_id}, merge=True)
            print(f"Saved shared config: {cfg_path}")
        return
    if backend == "ollama":
        if not shutil.which("ollama"):
            raise RuntimeError("ollama CLI not found. Install Ollama first (https://ollama.com).")
        res = subprocess.run(["ollama", "pull", model_id])
        if res.returncode != 0:
            raise RuntimeError(f"ollama pull {model_id} failed with exit code {res.returncode}")
        if not args.no_save:
            cfg_path, _ = save_user_config({"enabled": True, "backend": "ollama", "model": model_id}, merge=True)
            print(f"Saved shared config: {cfg_path}")
        return
    raise ValueError(f"setup is supported for 'mlx-vlm' and 'ollama', not '{backend}'")


def _run_config(args):
    target_path = (find_project_root() / PROJECT_CONFIG_REL) if args.project else default_config_path()
    scope = "project" if args.project else "user"
    if args.reset:
        cfg_path, existed = reset_user_config(config_path=target_path)
        payload = {"scope": scope, "configPath": str(cfg_path), "reset": True, "existed": existed, "config": {}}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Reset {scope} config: {cfg_path}" + (" (removed)" if existed else " (not present)"))
        return

    updates = {}
    if args.disable:
        updates["enabled"] = False
    elif args.enable:
        updates["enabled"] = True
    if args.backend is not None:
        updates["backend"] = None if args.backend == "auto" else args.backend
    if args.model is not None:
        if args.project and args.model:
            safe = _resolve_safe_project_model(args.model, find_project_root())
            if safe is None:
                raise ValueError("Project config --model path must stay inside the project root")
        updates["model"] = None if args.model == "" else args.model
    if args.endpoint is not None:
        if args.project and args.endpoint and not is_loopback_url(args.endpoint):
            raise ValueError("Project config --endpoint must use localhost / 127.0.0.1 / ::1")
        updates["endpoint"] = None if args.endpoint == "" else args.endpoint
    if args.ollama_host is not None:
        if args.project and args.ollama_host and not is_loopback_url(args.ollama_host):
            raise ValueError("Project config --ollama-host must use localhost / 127.0.0.1 / ::1")
        updates["ollamaHost"] = None if args.ollama_host == "" else args.ollama_host

    if updates:
        cfg_path, cfg = save_user_config(updates, config_path=target_path, merge=True)
    else:
        cfg_path = target_path
        cfg = load_project_config() if args.project else load_user_config(cfg_path)

    payload = {"scope": scope, "configPath": str(cfg_path), "exists": cfg_path.is_file(), "config": cfg}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Config path ({scope}): {cfg_path} ({'present' if cfg_path.is_file() else 'not set'})")
        if cfg:
            for key, value in cfg.items():
                print(f"  {key}: {value}")
        else:
            print("  (defaults: auto-detect)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    st_parser = subparsers.add_parser("status", help="Check whether a local VLM is ready without downloading weights")
    st_parser.add_argument("--ollama-host", help="Ollama server URL (default: $OLLAMA_HOST or http://127.0.0.1:11434)")
    st_parser.add_argument("--endpoint", help="OpenAI-compatible local server base URL (e.g. http://127.0.0.1:8000/v1)")
    st_parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    rec_parser = subparsers.add_parser("recommend", help="Recommend local VLM models for this machine")
    rec_parser.add_argument("--memory-gb", type=float, help="Override detected system RAM / GPU VRAM in GiB")
    rec_parser.add_argument("--tier", choices=TIERS, help="Select an explicit hardware tier")
    rec_parser.add_argument("--backend", choices=BACKENDS, default="auto", help="Target backend (default: auto)")
    rec_parser.add_argument("--family", choices=FAMILIES, default="auto", help="Model family preference (default: auto)")
    rec_parser.add_argument("--prefer", choices=PREFERENCES, default="fast", help="Optimize for speed or quality")
    rec_parser.add_argument("--all", action="store_true", help="Include the full model catalogs")
    rec_parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    setup_parser = subparsers.add_parser("setup", help="Explicitly download one local VLM model after user confirmation")
    setup_parser.add_argument("--backend", choices=("auto", "mlx-vlm", "ollama"), default="auto")
    setup_parser.add_argument("--model", help="Explicit model ID to download/pull")
    setup_parser.add_argument("--tier", choices=TIERS)
    setup_parser.add_argument("--family", choices=FAMILIES, default="auto")
    setup_parser.add_argument("--prefer", choices=PREFERENCES, default="fast")
    setup_parser.add_argument("--yes", action="store_true", help="Confirm model download after reviewing disk usage")
    setup_parser.add_argument("--force", action="store_true", help="Bypass free disk space safety headroom check")
    setup_parser.add_argument("--no-save", action="store_true", help="Do not save selected backend/model to shared user config")
    setup_parser.add_argument("--dry-run", action="store_true", help="Print what would be downloaded without downloading")

    cfg_parser = subparsers.add_parser("config", help="View or update user (~/.config/video-analysis/local-vlm.json) or project (.video-analysis/local-vlm.json) config")
    cfg_parser.add_argument("--project", action="store_true", help="Operate on the current project's .video-analysis/local-vlm.json instead of user config")
    toggle = cfg_parser.add_mutually_exclusive_group()
    toggle.add_argument("--disable", action="store_true", help="Disable local VLM across all repos and sessions on this machine")
    toggle.add_argument("--enable", action="store_true", help="Re-enable local VLM on this machine")
    toggle.add_argument("--reset", action="store_true", help="Remove user config file and return to auto-detection")
    cfg_parser.add_argument("--backend", choices=BACKENDS, help="Pin default backend ('auto' clears pin)")
    cfg_parser.add_argument("--model", help="Pin default model ID (empty string clears pin)")
    cfg_parser.add_argument("--endpoint", help="Save default local OpenAI-compatible endpoint URL")
    cfg_parser.add_argument("--ollama-host", help="Save default Ollama host URL")
    cfg_parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    loc_parser = subparsers.add_parser("locate", help="Locate an element in an image and output --crop coordinates")
    loc_parser.add_argument("image", type=Path, help="Input image path")
    loc_parser.add_argument("--query", required=True, help="Visual element to locate (e.g. 'pricing table')")
    loc_parser.add_argument("--backend", choices=BACKENDS, default="auto")
    loc_parser.add_argument("--endpoint", help="OpenAI-compatible local server base URL")
    loc_parser.add_argument("--ollama-host", help="Ollama server URL")
    loc_parser.add_argument("--model", help="Explicit model ID")
    loc_parser.add_argument("--tier", choices=TIERS, help="Hardware tier when --model is omitted")
    loc_parser.add_argument("--family", choices=FAMILIES, default="auto")
    loc_parser.add_argument("--prefer", choices=PREFERENCES, default="fast")
    loc_parser.add_argument("--coord-order", choices=COORD_ORDERS, default="auto",
                            help="Model output coordinate order (default: auto by family)")
    loc_parser.add_argument("--padding", type=float, default=0.02,
                            help="Normalized padding around detected boxes (default: 0.02)")
    loc_parser.add_argument("--max-tokens", type=int, default=256)
    loc_parser.add_argument("--allow-download", action="store_true",
                            help="Allow downloading weights if not cached locally")
    loc_parser.add_argument("--out", type=Path, help="Optional JSON output file")
    loc_parser.add_argument("--crop-only", action="store_true",
                            help="Print only the first normalized x,y,width,height crop string")

    scan_parser = subparsers.add_parser("scan", help="Triage multiple frames or a frames.json/sheets.json manifest")
    scan_parser.add_argument("inputs", nargs="+", type=Path,
                             help="Image files, directories, or frames.json / sheets.json manifests")
    scan_parser.add_argument("--question", help="Optional scene question for boolean candidate filtering")
    scan_parser.add_argument("--backend", choices=BACKENDS, default="auto")
    scan_parser.add_argument("--endpoint", help="OpenAI-compatible local server base URL")
    scan_parser.add_argument("--ollama-host", help="Ollama server URL")
    scan_parser.add_argument("--model", help="Explicit model ID")
    scan_parser.add_argument("--tier", choices=TIERS, help="Hardware tier when --model is omitted")
    scan_parser.add_argument("--family", choices=FAMILIES, default="auto")
    scan_parser.add_argument("--prefer", choices=PREFERENCES, default="fast")
    scan_parser.add_argument("--fps", type=float, help="Sampling FPS when scanning numbered frame directories")
    scan_parser.add_argument("--max-tokens", type=int, default=256)
    scan_parser.add_argument("--allow-download", action="store_true",
                             help="Allow downloading weights if not cached locally")
    scan_parser.add_argument("--out", type=Path, help="Optional JSONL output file")

    args = parser.parse_args()
    try:
        if args.command == "status":
            st = check_status(ollama_host=args.ollama_host, openai_endpoint=args.endpoint)
            if args.json:
                print(json.dumps(st, ensure_ascii=False, indent=2))
            else:
                _print_status(st)
            return

        if args.command == "recommend":
            report = recommend_report(
                memory_gb=args.memory_gb,
                tier=args.tier,
                family=args.family,
                prefer=args.prefer,
                backend=args.backend,
            )
            if args.all:
                report["catalog"] = [dict(entry) for entry in MODEL_CATALOG]
                report["ollamaCatalog"] = [dict(entry) for entry in OLLAMA_CATALOG]
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                _print_recommend_table(report, show_all=args.all)
            return

        if args.command == "setup":
            _run_setup(args)
            return

        if args.command == "config":
            _run_config(args)
            return

        model_id, runner_factory = _build_runtime_runner_factory(args)
        if args.command == "locate":
            result = locate_in_image(
                image_path=args.image,
                query=args.query,
                model_id=model_id,
                coord_order=args.coord_order,
                padding=args.padding,
                max_tokens=args.max_tokens,
                runner_factory=runner_factory,
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                write_json(args.out, result)
            if args.crop_only:
                if not result["matches"]:
                    parser.exit(1, f"No bounding box found for query: {args.query}\n")
                print(result["matches"][0]["crop"])
            else:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            return

        if args.command == "scan":
            if args.fps is not None and (not math.isfinite(args.fps) or args.fps <= 0):
                raise ValueError("fps must be a positive finite number")
            records = scan_frames(
                inputs=args.inputs,
                question=args.question,
                model_id=model_id,
                fps=args.fps,
                max_tokens=args.max_tokens,
                out_path=args.out,
                runner_factory=runner_factory,
            )
            if args.out is not None:
                print(f"{len(records)} frames -> {args.out}")
            else:
                for record in records:
                    print(json.dumps(record, ensure_ascii=False))
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
