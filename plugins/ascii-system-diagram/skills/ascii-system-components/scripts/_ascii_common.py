"""ascii-system-components 스크립트(scan_repo.py, render_ascii.py)가 공유하는 사실 수집·폭 계산 유틸리티.

Python 3.9 이상 표준 라이브러리만 사용한다.
"""
from __future__ import annotations

import ast
import json
import os
import posixpath
import re
import subprocess
import unicodedata
import warnings
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Sequence


SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".claude",
        ".cursor",
        ".idea",
        ".tmp",
        ".worktrees",
        "node_modules",
        "dist",
        "build",
        "target",
        "out",
        ".next",
        ".nuxt",
        "coverage",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "venv",
        ".venv",
        "site-packages",
        "vendor",
        "Pods",
        ".gradle",
        "testdata",
        ".atlas",
    }
)

LANG_BY_SUFFIX: dict[str, str] = {
    ".py": "py",
    ".ts": "js",
    ".tsx": "js",
    ".mts": "js",
    ".cts": "js",
    ".js": "js",
    ".jsx": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".java": "jvm",
    ".kt": "jvm",
    ".kts": "jvm",
    ".go": "go",
    ".sql": "sql",
    ".prisma": "prisma",
}

IGNORED_HOSTS = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
        "example.com",
        "example.org",
        "example.net",
        "schema.org",
        "www.w3.org",
        "w3.org",
        "agent-plugins.org",
    }
)

EMPTY_TREE_HASH = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

# Import & fact extraction patterns
JS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]"""
    r"""|(?:require|import)\(\s*['"]([^'"]+)['"]\s*\)"""
)
PY_IMPORT_FALLBACK_RE = re.compile(r"^\s*(?:from\s+(\.*[\w.]*)\s+import\s+([\w, *]+)|import\s+([\w., ]+))", re.MULTILINE)
JVM_PKG_RE = re.compile(r"^\s*package\s+([\w.]+)", re.MULTILINE)
JVM_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.*]+)", re.MULTILINE)
GO_MOD_RE = re.compile(r"^\s*module\s+(\S+)", re.MULTILINE)
GO_SINGLE_IMPORT_RE = re.compile(r'^\s*import\s+(?:[\w.]+\s+)?"([^"]+)"', re.MULTILINE)
GO_BLOCK_IMPORT_RE = re.compile(r"import\s*\(([\s\S]*?)\)")
GO_QUOTED_RE = re.compile(r'"([^"]+)"')

HOST_RE = re.compile(r"https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,})(?:[:/\s\"'`)|>]|$)")
ENV_KEY_PATTERNS = (
    re.compile(r"""process\.env\.([A-Z][A-Z0-9_]{2,})"""),
    re.compile(r"""process\.env\[['"]([A-Z][A-Z0-9_]{2,})['"]\]"""),
    re.compile(r"""os\.environ(?:\.get)?[\(\[]\s*['"]([A-Z][A-Z0-9_]{2,})['"]"""),
    re.compile(r"""os\.getenv\(\s*['"]([A-Z][A-Z0-9_]{2,})['"]"""),
    re.compile(r"""System\.getenv\(\s*"([A-Z][A-Z0-9_]{2,})"\)"""),
    re.compile(r"""import\.meta\.env\.([A-Z][A-Z0-9_]{2,})"""),
)

SQL_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w+)[\"`\]]?\s*\(([\s\S]*?)\);",
    re.IGNORECASE,
)
SQL_REF_RE = re.compile(
    r"REFERENCES\s+(?:[\"`\[]?\w+[\"`\]]?\.)?[\"`\[]?(\w+)[\"`\]]?",
    re.IGNORECASE,
)
PRISMA_MODEL_RE = re.compile(r"^\s*model\s+(\w+)\s*\{([\s\S]*?)^\s*\}", re.MULTILINE)
DRIZZLE_TABLE_RE = re.compile(
    r"(?:const|let|var)\s+(\w+)\s*=\s*(?:pgTable|mysqlTable|sqliteTable)\(\s*['\"](\w+)['\"]\s*,\s*\{([\s\S]*?)\}\s*(?:,|\))",
)
JPA_ENTITY_RE = re.compile(r"@Entity\b")
JPA_TABLE_RE = re.compile(r'@Table\s*\([^)]*name\s*=\s*"([^"]+)"')
JPA_CLASS_RE = re.compile(r"\bclass\s+(\w+)")


@dataclass(frozen=True)
class TableInfo:
    name: str
    file: str
    columns: list[str] = field(default_factory=list)
    pk: list[str] = field(default_factory=list)
    fks: list[tuple[str, str]] = field(default_factory=list)
    symbol: str = ""
    lang: str = ""


@dataclass(frozen=True)
class FileChange:
    path: str
    status: str
    added: int
    removed: int
    prev_path: str | None = None


@dataclass(frozen=True)
class GitDiffFacts:
    label: str
    files: list[FileChange]
    added_edges: list[tuple[str, str]]
    removed_edges: list[tuple[str, str]]


@dataclass
class RepoIndex:
    repo: Path
    files: list[str]
    file_set: set[str]
    sources: dict[str, str]
    py_modules: dict[str, str]
    jvm_classes: dict[str, str]
    jvm_packages: dict[str, list[str]]
    go_modules: list[tuple[str, str]]
    go_dirs: dict[str, list[str]]


def char_width(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    return sum(char_width(ch) for ch in text)


def pad_right(text: str, target_width: int) -> str:
    pad = max(0, target_width - display_width(text))
    return text + (" " * pad)


def truncate_width(text: str, max_width: int, suffix: str = "...") -> str:
    if display_width(text) <= max_width:
        return text
    suffix_w = display_width(suffix)
    if max_width <= suffix_w:
        return suffix[:max_width]
    out: list[str] = []
    used = 0
    limit = max_width - suffix_w
    for ch in text:
        w = char_width(ch)
        if used + w > limit:
            break
        out.append(ch)
        used += w
    return "".join(out).rstrip() + suffix


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """POSIX glob(`**`, `*`, `?`)을 정규식으로 변환한다."""
    normalized = pattern.strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    parts: list[str] = ["^"]
    i = 0
    n = len(normalized)
    while i < n:
        ch = normalized[i]
        if normalized[i : i + 3] == "**/":
            parts.append("(?:.*/)?")
            i += 3
        elif normalized[i : i + 2] == "**":
            parts.append(".*")
            i += 2
        elif ch == "*":
            parts.append("[^/]*")
            i += 1
        elif ch == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(ch))
            i += 1
    parts.append("$")
    return re.compile("".join(parts))


def matches_any_glob(rel_path: str, compiled: Sequence[re.Pattern[str]]) -> bool:
    return any(rx.match(rel_path) for rx in compiled)


def lang_of(rel_path: str) -> str | None:
    return LANG_BY_SUFFIX.get(Path(rel_path).suffix.lower())


def list_repo_files(repo: Path, exclude: Sequence[str] = ()) -> list[str]:
    exclude_res = [glob_to_regex(pat) for pat in exclude]
    collected: list[str] = []
    for root, dirs, filenames in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        rel_dir = Path(root).relative_to(repo).as_posix()
        for fname in sorted(filenames):
            rel = fname if rel_dir == "." else f"{rel_dir}/{fname}"
            if matches_any_glob(rel, exclude_res):
                continue
            collected.append(rel)
    return collected


def _read_text_safe(path: Path, max_bytes: int = 512_000) -> str:
    try:
        if path.stat().st_size > max_bytes:
            return ""
        raw = path.read_bytes()
    except OSError:
        return ""
    if b"\x00" in raw[:4096]:
        return ""
    return raw.decode("utf-8", errors="replace")


def build_repo_index(repo: Path, exclude: Sequence[str] = ()) -> RepoIndex:
    repo = repo.resolve()
    files = list_repo_files(repo, exclude=exclude)
    file_set = set(files)
    sources: dict[str, str] = {}
    py_modules: dict[str, str] = {}
    jvm_classes: dict[str, str] = {}
    jvm_packages: dict[str, list[str]] = {}
    go_modules: list[tuple[str, str]] = []
    go_dirs: dict[str, list[str]] = {}

    for rel in files:
        lang = lang_of(rel)
        base = Path(rel).name
        if lang or base in {
            "package.json",
            "pyproject.toml",
            "requirements.txt",
            "go.mod",
            "Cargo.toml",
            "pom.xml",
            "build.gradle",
            "build.gradle.kts",
        }:
            text = _read_text_safe(repo / rel)
            sources[rel] = text
        else:
            text = ""

        if lang == "py":
            mod = rel[:-3].replace("/", ".")
            if mod.endswith(".__init__"):
                mod = mod[: -len(".__init__")]
            py_modules[mod] = rel
            if mod.startswith("src."):
                py_modules[mod[4:]] = rel
        elif lang == "jvm":
            pkg_match = JVM_PKG_RE.search(text)
            pkg = pkg_match.group(1) if pkg_match else ""
            stem = Path(rel).stem
            fqn = f"{pkg}.{stem}" if pkg else stem
            jvm_classes[fqn] = rel
            if pkg:
                jvm_packages.setdefault(pkg, []).append(rel)
        elif lang == "go":
            go_dir = posixpath.dirname(rel)
            go_dirs.setdefault(go_dir, []).append(rel)
        elif base == "go.mod":
            mod_match = GO_MOD_RE.search(text)
            if mod_match:
                go_modules.append((mod_match.group(1), posixpath.dirname(rel)))

    go_modules.sort(key=lambda pair: len(pair[0]), reverse=True)
    return RepoIndex(
        repo=repo,
        files=files,
        file_set=file_set,
        sources=sources,
        py_modules=py_modules,
        jvm_classes=jvm_classes,
        jvm_packages=jvm_packages,
        go_modules=go_modules,
        go_dirs=go_dirs,
    )


def _resolve_js_target(rel_path: str, spec: str, file_set: set[str]) -> str | None:
    if spec.startswith("@/"):
        bases = [spec[2:], f"src/{spec[2:]}"]
    elif spec.startswith("."):
        joined = posixpath.normpath(posixpath.join(posixpath.dirname(rel_path), spec))
        bases = [joined]
    else:
        return None

    for base in bases:
        candidates = [base]
        # TypeScript ESM은 import에서 .js를 쓰고 실제 파일은 .ts/.tsx인 경우가 많다.
        if base.endswith(".js"):
            candidates.extend([base[:-3] + ".ts", base[:-3] + ".tsx"])
        elif base.endswith(".jsx"):
            candidates.append(base[:-4] + ".tsx")
        elif base.endswith(".mjs"):
            candidates.append(base[:-4] + ".mts")
        for ext in (".ts", ".tsx", ".mts", ".js", ".jsx", ".mjs", "/index.ts", "/index.tsx", "/index.js"):
            candidates.append(base + ext)
        for cand in candidates:
            if cand in file_set:
                return cand
    return None


def _js_external_pkg(spec: str) -> str:
    if spec.startswith("@"):
        parts = spec.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else spec
    return spec.split("/", 1)[0]


def _extract_js_imports(rel_path: str, text: str, index: RepoIndex) -> tuple[list[str], list[str]]:
    local: list[str] = []
    external: list[str] = []
    for m in JS_IMPORT_RE.finditer(text):
        spec = m.group(1) or m.group(2)
        if not spec:
            continue
        target = _resolve_js_target(rel_path, spec, index.file_set)
        if target and target != rel_path:
            local.append(target)
        elif not spec.startswith(".") and not spec.startswith("@/"):
            external.append(_js_external_pkg(spec))
    return sorted(set(local)), sorted(set(external))


def _resolve_py_module(mod_name: str, index: RepoIndex) -> str | None:
    if mod_name in index.py_modules:
        return index.py_modules[mod_name]
    parts = mod_name.split(".")
    while len(parts) > 1:
        parts.pop()
        prefix = ".".join(parts)
        if prefix in index.py_modules:
            return index.py_modules[prefix]
    return None


def _extract_py_imports(rel_path: str, text: str, index: RepoIndex) -> tuple[list[str], list[str]]:
    local: set[str] = set()
    external: set[str] = set()
    rel_dir_parts = [p for p in posixpath.dirname(rel_path).split("/") if p]

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(text)
    except SyntaxError:
        tree = None

    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = _resolve_py_module(alias.name, index)
                    if target and target != rel_path:
                        local.add(target)
                    elif not target:
                        external.add(alias.name.split(".", 1)[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    up = max(0, len(rel_dir_parts) - (node.level - 1))
                    base_parts = rel_dir_parts[:up]
                    if node.module:
                        base_parts.extend(node.module.split("."))
                    base_mod = ".".join(base_parts)
                    candidates = [base_mod] if base_mod else []
                    for alias in node.names:
                        if alias.name != "*":
                            candidates.append(f"{base_mod}.{alias.name}" if base_mod else alias.name)
                    for cand in candidates:
                        target = _resolve_py_module(cand, index)
                        if target and target != rel_path:
                            local.add(target)
                elif node.module:
                    matched = False
                    for alias in node.names:
                        if alias.name != "*":
                            target = _resolve_py_module(f"{node.module}.{alias.name}", index)
                            if target and target != rel_path:
                                local.add(target)
                                matched = True
                    target = _resolve_py_module(node.module, index)
                    if target and target != rel_path:
                        local.add(target)
                        matched = True
                    if not matched:
                        external.add(node.module.split(".", 1)[0])
    else:
        for m in PY_IMPORT_FALLBACK_RE.finditer(text):
            from_mod, _, imp_list = m.groups()
            if from_mod and not from_mod.startswith("."):
                target = _resolve_py_module(from_mod, index)
                if target and target != rel_path:
                    local.add(target)
                elif not target:
                    external.add(from_mod.split(".", 1)[0])
            elif imp_list:
                for raw in imp_list.split(","):
                    mod = raw.strip().split(" ")[0]
                    if not mod:
                        continue
                    target = _resolve_py_module(mod, index)
                    if target and target != rel_path:
                        local.add(target)
                    elif not target:
                        external.add(mod.split(".", 1)[0])

    return sorted(local), sorted(external)


def _extract_jvm_imports(rel_path: str, text: str, index: RepoIndex) -> tuple[list[str], list[str]]:
    local: set[str] = set()
    external: set[str] = set()
    for m in JVM_IMPORT_RE.finditer(text):
        imp = m.group(1)
        if imp.endswith(".*"):
            pkg = imp[:-2]
            if pkg in index.jvm_packages:
                for target in index.jvm_packages[pkg]:
                    if target != rel_path:
                        local.add(target)
            else:
                external.add(pkg)
        elif imp in index.jvm_classes:
            target = index.jvm_classes[imp]
            if target != rel_path:
                local.add(target)
        else:
            external.add(imp)
    return sorted(local), sorted(external)


def _extract_go_imports(rel_path: str, text: str, index: RepoIndex) -> tuple[list[str], list[str]]:
    specs: set[str] = set(GO_SINGLE_IMPORT_RE.findall(text))
    for block in GO_BLOCK_IMPORT_RE.findall(text):
        specs.update(GO_QUOTED_RE.findall(block))
    local: set[str] = set()
    external: set[str] = set()
    for spec in specs:
        matched_local = False
        for mod_path, mod_dir in index.go_modules:
            if spec == mod_path or spec.startswith(mod_path + "/"):
                sub = spec[len(mod_path) :].lstrip("/")
                target_dir = posixpath.normpath(posixpath.join(mod_dir, sub)) if mod_dir else sub
                for target in index.go_dirs.get(target_dir, []):
                    if target != rel_path:
                        local.add(target)
                matched_local = True
                break
        if not matched_local:
            external.add(spec)
    return sorted(local), sorted(external)


def extract_imports(rel_path: str, text: str, index: RepoIndex) -> tuple[list[str], list[str]]:
    lang = lang_of(rel_path)
    if lang == "js":
        return _extract_js_imports(rel_path, text, index)
    if lang == "py":
        return _extract_py_imports(rel_path, text, index)
    if lang == "jvm":
        return _extract_jvm_imports(rel_path, text, index)
    if lang == "go":
        return _extract_go_imports(rel_path, text, index)
    return [], []


def extract_external_hosts(text: str) -> set[str]:
    hosts: set[str] = set()
    for m in HOST_RE.finditer(text):
        host = m.group(1).lower().rstrip(".")
        if host in IGNORED_HOSTS or host.endswith(".local") or host.endswith(".example"):
            continue
        hosts.add(host)
    return hosts


def extract_env_keys(text: str) -> set[str]:
    keys: set[str] = set()
    for pattern in ENV_KEY_PATTERNS:
        keys.update(pattern.findall(text))
    return keys


def _snake_case(name: str) -> str:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()


def _split_top_level_commas(body: str) -> list[str]:
    """괄호 깊이와 문자열 리터럴을 지키면서 최상위 쉼표로 항목을 나눈다."""
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch == "-" and i + 1 < n and body[i + 1] == "-":
            while i < n and body[i] != "\n":
                i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            item = "".join(buf).strip()
            if item:
                items.append(item)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def extract_tables(rel_path: str, text: str) -> list[TableInfo]:
    tables: list[TableInfo] = []
    suffix = Path(rel_path).suffix.lower()

    if suffix == ".sql" or (lang_of(rel_path) is None and "CREATE TABLE" in text.upper()):
        for m in SQL_TABLE_RE.finditer(text):
            tname, body = m.group(1), m.group(2)
            columns: list[str] = []
            pk: list[str] = []
            fks: list[tuple[str, str]] = []
            for raw_item in _split_top_level_commas(body):
                line = " ".join(raw_item.split())
                if not line:
                    continue
                upper = line.upper()
                if upper.startswith(("PRIMARY KEY", "FOREIGN KEY", "CONSTRAINT", "UNIQUE", "CHECK", "INDEX")):
                    fk_col = re.search(r"FOREIGN\s+KEY\s*\(\s*[\"`\[]?(\w+)", line, re.IGNORECASE)
                    fk_ref = SQL_REF_RE.search(line)
                    if fk_col and fk_ref:
                        fks.append((fk_col.group(1), fk_ref.group(1)))
                    pk_cols = re.search(r"PRIMARY\s+KEY\s*\(([^)]+)\)", line, re.IGNORECASE)
                    if pk_cols:
                        pk.extend(c.strip().strip('"`[]') for c in pk_cols.group(1).split(","))
                    continue
                col_match = re.match(r"[\"`\[]?(\w+)[\"`\]]?\s+", line)
                if not col_match:
                    continue
                col = col_match.group(1)
                columns.append(col)
                if "PRIMARY KEY" in upper:
                    pk.append(col)
                ref_match = SQL_REF_RE.search(line)
                if ref_match:
                    fks.append((col, ref_match.group(1)))
            tables.append(TableInfo(name=tname, file=rel_path, columns=columns, pk=pk, fks=fks, lang="sql"))

    if suffix == ".prisma":
        model_names = [m.group(1) for m in PRISMA_MODEL_RE.finditer(text)]
        model_set = set(model_names)
        for m in PRISMA_MODEL_RE.finditer(text):
            mname, body = m.group(1), m.group(2)
            columns, pk, fks = [], [], []
            for raw_line in body.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("//") or line.startswith("@@"):
                    continue
                parts = line.split()
                if len(parts) < 2:
                    continue
                col, ftype = parts[0], parts[1].rstrip("?[]")
                columns.append(col)
                if "@id" in line:
                    pk.append(col)
                if ftype in model_set and "@relation" in line:
                    fks.append((col, ftype))
            tables.append(TableInfo(name=mname, file=rel_path, columns=columns, pk=pk, fks=fks, symbol=mname, lang="prisma"))

    if lang_of(rel_path) == "js" and any(k in text for k in ("pgTable(", "mysqlTable(", "sqliteTable(")):
        raw_drizzle: list[tuple[str, str, str]] = []
        sym_to_name: dict[str, str] = {}
        for m in DRIZZLE_TABLE_RE.finditer(text):
            sym, tname, body = m.group(1), m.group(2), m.group(3)
            raw_drizzle.append((sym, tname, body))
            sym_to_name[sym] = tname
        for sym, tname, body in raw_drizzle:
            columns, pk, fks = [], [], []
            for raw_line in body.splitlines():
                line = raw_line.strip()
                col_m = re.match(r"(\w+)\s*:", line)
                if not col_m:
                    continue
                col = col_m.group(1)
                columns.append(col)
                if ".primaryKey(" in line:
                    pk.append(col)
                ref_m = re.search(r"\.references\(\s*\(\s*\)\s*=>\s*(\w+)\.", line)
                if ref_m:
                    target = sym_to_name.get(ref_m.group(1), ref_m.group(1))
                    fks.append((col, target))
            tables.append(TableInfo(name=tname, file=rel_path, columns=columns, pk=pk, fks=fks, symbol=sym, lang="js"))

    if lang_of(rel_path) == "jvm" and JPA_ENTITY_RE.search(text):
        cls_m = JPA_CLASS_RE.search(text)
        if cls_m:
            cls_name = cls_m.group(1)
            tbl_m = JPA_TABLE_RE.search(text)
            tname = tbl_m.group(1) if tbl_m else _snake_case(cls_name)
            tables.append(TableInfo(name=tname, file=rel_path, symbol=cls_name, lang="jvm"))

    return tables


def read_manifests(repo: Path) -> dict[str, list[str]]:
    """저장소 루트의 주요 매니페스트에서 선언된 외부 패키지 이름을 요약한다."""
    manifests: dict[str, list[str]] = {}
    pkg_json = repo / "package.json"
    if pkg_json.is_file():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            deps = sorted(set((data.get("dependencies") or {}).keys()) | set((data.get("devDependencies") or {}).keys()))
            manifests["package.json"] = deps
        except (OSError, json.JSONDecodeError):
            pass

    pyproject = repo / "pyproject.toml"
    if pyproject.is_file():
        text = _read_text_safe(pyproject)
        deps = re.findall(r'^\s*"([A-Za-z0-9_.-]+)', text, re.MULTILINE)
        manifests["pyproject.toml"] = sorted(set(deps))

    req_txt = repo / "requirements.txt"
    if req_txt.is_file():
        deps = []
        for line in _read_text_safe(req_txt).splitlines():
            clean = line.strip().split("#", 1)[0].strip()
            if clean and not clean.startswith("-"):
                deps.append(re.split(r"[=<>!~\[; ]", clean, maxsplit=1)[0])
        manifests["requirements.txt"] = sorted(set(d for d in deps if d))

    go_mod = repo / "go.mod"
    if go_mod.is_file():
        text = _read_text_safe(go_mod)
        deps = re.findall(r"^\s*([a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/\S+)\s+v", text, re.MULTILINE)
        manifests["go.mod"] = sorted(set(deps))

    return manifests


def _run_git(repo: Path, args: Sequence[str]) -> str | None:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return None
    return res.stdout


def _parse_numstat_and_summary(output: str) -> list[FileChange]:
    created: set[str] = set()
    deleted: set[str] = set()
    changes: list[FileChange] = []
    for line in output.splitlines():
        m_mode = re.match(r"^\s*(create|delete) mode \d+ (.+)$", line)
        if m_mode:
            if m_mode.group(1) == "create":
                created.add(m_mode.group(2))
            else:
                deleted.add(m_mode.group(2))
    for line in output.splitlines():
        m = re.match(r"^(\d+|-)\t(\d+|-)\t(.+)$", line)
        if not m:
            continue
        added = int(m.group(1)) if m.group(1).isdigit() else 0
        removed = int(m.group(2)) if m.group(2).isdigit() else 0
        raw_path = m.group(3)
        prev_path: str | None = None
        brace_m = re.match(r"^(.*)\{(.*) => (.*)\}(.*)$", raw_path)
        plain_m = re.match(r"^(.+) => (.+)$", raw_path)
        if brace_m:
            prev_path = (brace_m.group(1) + brace_m.group(2) + brace_m.group(4)).replace("//", "/")
            path = (brace_m.group(1) + brace_m.group(3) + brace_m.group(4)).replace("//", "/")
        elif plain_m:
            prev_path = plain_m.group(1)
            path = plain_m.group(2)
        else:
            path = raw_path

        if path in created:
            status = "A"
        elif path in deleted:
            status = "D"
        elif prev_path:
            status = "R"
        else:
            status = "M"
        changes.append(FileChange(path=path, status=status, added=added, removed=removed, prev_path=prev_path))
    return changes


def collect_git_diff(
    repo: Path,
    index: RepoIndex,
    *,
    git_range: str | None = None,
    commits: int | None = None,
    uncommitted: bool = False,
) -> GitDiffFacts | None:
    """git 변경 범위의 파일별 +추가/-삭제와 새로 생기거나 사라진 로컬 import 간선을 계산한다."""
    if not _run_git(repo, ["rev-parse", "--git-dir"]):
        return None

    base_ref: str | None = None
    head_ref: str | None = None
    label: str

    if uncommitted:
        label = "working-tree (vs HEAD)"
        base_ref = "HEAD" if _run_git(repo, ["rev-parse", "--verify", "HEAD"]) else EMPTY_TREE_HASH
        diff_out = _run_git(repo, ["diff", "--numstat", "--summary", "-M", base_ref]) or ""
        changes = _parse_numstat_and_summary(diff_out)
        seen = {c.path for c in changes}
        untracked = _run_git(repo, ["ls-files", "--others", "--exclude-standard"]) or ""
        for rel in untracked.splitlines():
            rel = rel.strip()
            if not rel or rel in seen:
                continue
            text = _read_text_safe(repo / rel)
            line_count = len(text.splitlines()) if text else 0
            changes.append(FileChange(path=rel, status="A", added=line_count, removed=0))
    elif git_range:
        label = git_range
        diff_out = _run_git(repo, ["diff", "--numstat", "--summary", "-M", git_range])
        if diff_out is None:
            return None
        changes = _parse_numstat_and_summary(diff_out)
        if "..." in git_range:
            left, right = git_range.split("...", 1)
            right = right or "HEAD"
            mb = _run_git(repo, ["merge-base", left, right])
            base_ref = mb.strip() if mb else left
            head_ref = right
        elif ".." in git_range:
            left, right = git_range.split("..", 1)
            base_ref = left
            head_ref = right or "HEAD"
    elif commits is not None and commits > 0:
        label = f"last {commits} commit(s)"
        rev_list = _run_git(repo, ["rev-list", "--first-parent", f"-n{commits + 1}", "HEAD"])
        if rev_list is None:
            return None
        revs = [r.strip() for r in rev_list.splitlines() if r.strip()]
        if not revs:
            return GitDiffFacts(label=label, files=[], added_edges=[], removed_edges=[])
        head_ref = revs[0]
        base_ref = revs[commits] if len(revs) > commits else EMPTY_TREE_HASH
        diff_out = _run_git(repo, ["diff", "--numstat", "--summary", "-M", base_ref, head_ref]) or ""
        changes = _parse_numstat_and_summary(diff_out)
    else:
        return None

    # 변경된 코드 파일의 이전/이후 import를 비교해 추가·삭제된 간선을 계산한다.
    added_edges: set[tuple[str, str]] = set()
    removed_edges: set[tuple[str, str]] = set()
    for ch in changes:
        if not lang_of(ch.path):
            continue
        before_path = ch.prev_path or ch.path
        before_text = ""
        if base_ref and base_ref != EMPTY_TREE_HASH and ch.status != "A":
            before_text = _run_git(repo, ["show", f"{base_ref}:{before_path}"]) or ""
        if uncommitted:
            after_text = _read_text_safe(repo / ch.path) if (repo / ch.path).is_file() else ""
        elif head_ref and ch.status != "D":
            after_text = _run_git(repo, ["show", f"{head_ref}:{ch.path}"]) or ""
        else:
            after_text = ""

        before_local = set(extract_imports(before_path, before_text, index)[0]) if before_text else set()
        after_local = set(extract_imports(ch.path, after_text, index)[0]) if after_text else set()
        for target in after_local - before_local:
            added_edges.add((ch.path, target))
        for target in before_local - after_local:
            removed_edges.add((ch.path, target))

    return GitDiffFacts(
        label=label,
        files=changes,
        added_edges=sorted(added_edges),
        removed_edges=sorted(removed_edges),
    )


def summarize_repo_facts(
    repo: Path,
    *,
    exclude: Sequence[str] = (),
    git_range: str | None = None,
    commits: int | None = None,
    uncommitted: bool = False,
) -> dict:
    """저장소의 사실 정보(디렉터리·언어·외부 호스트·환경변수 키·테이블·모듈 연결·git 변경)를 수집한다."""
    index = build_repo_index(repo, exclude=exclude)
    by_lang: dict[str, int] = {}
    by_dir: dict[str, int] = {}
    hosts: set[str] = set()
    env_keys: set[str] = set()
    tables: list[TableInfo] = []
    module_edges: dict[tuple[str, str], int] = {}
    external_pkgs: dict[str, int] = {}

    def top_bucket(rel_path: str) -> str:
        parts = rel_path.split("/")
        if len(parts) == 1:
            return "(root)"
        if parts[0] in ("src", "app", "packages", "plugins", "services", "libs") and len(parts) >= 3:
            return f"{parts[0]}/{parts[1]}"
        return parts[0]

    for rel in index.files:
        lang = lang_of(rel) or "other"
        by_lang[lang] = by_lang.get(lang, 0) + 1
        bucket = top_bucket(rel)
        by_dir[bucket] = by_dir.get(bucket, 0) + 1

        text = index.sources.get(rel, "")
        if not text:
            continue
        hosts.update(extract_external_hosts(text))
        env_keys.update(extract_env_keys(text))
        tables.extend(extract_tables(rel, text))

        local_targets, ext_pkgs = extract_imports(rel, text, index)
        src_bucket = top_bucket(rel)
        for target in local_targets:
            dst_bucket = top_bucket(target)
            if src_bucket != dst_bucket:
                module_edges[(src_bucket, dst_bucket)] = module_edges.get((src_bucket, dst_bucket), 0) + 1
        for pkg in ext_pkgs:
            external_pkgs[pkg] = external_pkgs.get(pkg, 0) + 1

    connections = [
        {"from": src, "to": dst, "weight": weight}
        for (src, dst), weight in sorted(module_edges.items(), key=lambda kv: (-kv[1], kv[0]))[:40]
    ]
    git_diff = collect_git_diff(
        index.repo,
        index,
        git_range=git_range,
        commits=commits,
        uncommitted=uncommitted,
    )

    return {
        "repo": str(index.repo),
        "total_files": len(index.files),
        "languages": dict(sorted(by_lang.items(), key=lambda kv: (-kv[1], kv[0]))),
        "directories": dict(sorted(by_dir.items(), key=lambda kv: (-kv[1], kv[0]))),
        "manifests": read_manifests(index.repo),
        "external_packages": [
            {"name": name, "count": count}
            for name, count in sorted(external_pkgs.items(), key=lambda kv: (-kv[1], kv[0]))[:30]
        ],
        "external_hosts": sorted(hosts),
        "env_keys": sorted(env_keys),
        "tables": [
            {
                "name": t.name,
                "file": t.file,
                "columns": t.columns,
                "pk": t.pk,
                "fks": [list(fk) for fk in t.fks],
            }
            for t in tables
        ],
        "connections": connections,
        "git_diff": (
            {
                "label": git_diff.label,
                "files": [asdict(f) for f in git_diff.files],
                "added_edges": [list(e) for e in git_diff.added_edges],
                "removed_edges": [list(e) for e in git_diff.removed_edges],
            }
            if git_diff is not None
            else None
        ),
    }
