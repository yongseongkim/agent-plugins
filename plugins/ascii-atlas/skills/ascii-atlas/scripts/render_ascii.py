#!/usr/bin/env python3
"""Atlas 스타일 JSON 모델을 ASCII 시스템 구조 다이어그램으로 결정론적 렌더링한다.

지원 뷰:
- containers (Level 1): Actors -> System(컨테이너·저장소 계층) -> Outside Services
- drill (Level 2): 특정 컨테이너 내부의 기능 그룹 또는 DB 테이블·FK와 입출력 게이트웨이
- diff: git 변경 범위의 +추가/-삭제와 간선 변화([NEW]/[DEL])를 전체 지도와 변경 컨테이너에 겹쳐 표시
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from _ascii_common import (
    FileChange,
    GitDiffFacts,
    RepoIndex,
    TableInfo,
    build_repo_index,
    collect_git_diff,
    display_width,
    extract_imports,
    extract_tables,
    glob_to_regex,
    lang_of,
    matches_any_glob,
    pad_right,
    truncate_width,
)


DEFAULT_MAX_WIDTH = 88


@dataclass(frozen=True)
class BoxStyle:
    tl: str
    tr: str
    bl: str
    br: str
    h: str
    v: str
    down: str
    up: str


ASCII_STYLE = BoxStyle(tl="+", tr="+", bl="+", br="+", h="-", v="|", down="v", up="^")
UNICODE_STYLE = BoxStyle(tl="┌", tr="┐", bl="└", br="┘", h="─", v="│", down="▼", up="▲")


@dataclass
class ModelNode:
    id: str
    kind: str
    name: str
    summary: str = ""
    parent: str | None = None
    children: list[str] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    quiet: bool = False
    tables_flag: bool = False
    manual_tables: list[dict] = field(default_factory=list)
    detect: dict | None = None
    file_count: int = 0
    detected_tables: list[TableInfo] = field(default_factory=list)


@dataclass
class NodeDelta:
    files: int = 0
    added: int = 0
    removed: int = 0
    statuses: set[str] = field(default_factory=set)

    @property
    def touched(self) -> bool:
        return self.files > 0

    def badge(self) -> str:
        if not self.touched:
            return ""
        if self.statuses == {"A"}:
            prefix = "+"
        elif self.statuses == {"D"}:
            prefix = "-"
        else:
            prefix = "~"
        return f"{prefix} +{self.added} -{self.removed} ({self.files}f)"


@dataclass(frozen=True)
class RawEdge:
    src: str
    dst: str
    label: str = ""
    delta: str = ""  # "", "NEW", "DEL"


@dataclass(frozen=True)
class DisplayEdge:
    src_id: str
    dst_id: str
    src_name: str
    dst_name: str
    label: str
    delta: str = ""  # "", "NEW", "DEL"


@dataclass
class GroundedAtlas:
    name: str
    root_id: str
    nodes: dict[str, ModelNode]
    edges: list[RawEdge]
    repo_grounded: bool
    file_owner: dict[str, str] = field(default_factory=dict)
    unplaced_files: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    used_externals: set[str] = field(default_factory=set)
    deltas: dict[str, NodeDelta] = field(default_factory=dict)
    diff_label: str = ""
    off_map_changes: int = 0
    table_users: dict[str, set[str]] = field(default_factory=dict)


def _strip_jsonc(raw: str) -> str:
    """JSONC의 //·/* */ 주석과 후행 쉼표를 제거한다."""
    pattern = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*[\s\S]*?\*/')
    without_comments = pattern.sub(lambda m: m.group(1) or "", raw)
    return re.sub(r",(\s*[}\]])", r"\1", without_comments)


def load_model(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    return json.loads(_strip_jsonc(raw))


def _parse_tree(model: dict) -> tuple[str, dict[str, ModelNode], list[tuple[str, list[re.Pattern[str]]]]]:
    root = model.get("root")
    if not isinstance(root, dict):
        raise ValueError("model.json에는 최상위 'root' 객체가 필요하다.")

    nodes: dict[str, ModelNode] = {}
    leaf_rules: list[tuple[str, list[re.Pattern[str]]]] = []

    def walk(raw_node: dict, parent_id: str | None) -> str:
        nid = str(raw_node["id"])
        default_kind = "world" if parent_id is None else "group"
        kind = str(raw_node.get("kind") or default_kind)
        raw_tables = raw_node.get("tables")
        tables_flag = raw_tables is True
        manual_tables = raw_tables if isinstance(raw_tables, list) else []
        node = ModelNode(
            id=nid,
            kind=kind,
            name=str(raw_node.get("name") or nid),
            summary=str(raw_node.get("summary") or ""),
            parent=parent_id,
            paths=list(raw_node.get("paths") or []),
            quiet=bool(raw_node.get("quiet", False)),
            tables_flag=tables_flag,
            manual_tables=manual_tables,
            detect=raw_node.get("detect") if isinstance(raw_node.get("detect"), dict) else None,
        )
        nodes[nid] = node
        if node.paths:
            leaf_rules.append((nid, [glob_to_regex(p) for p in node.paths]))
        for child in raw_node.get("children") or []:
            cid = walk(child, nid)
            node.children.append(cid)
        return nid

    root_id = walk(root, None)
    return root_id, nodes, leaf_rules


def _references_table(text: str, tbl: TableInfo) -> bool:
    """파일 경로 import 문자열 오탐을 피하면서 실제 SQL·ORM 테이블 참조만 판별한다."""
    if tbl.symbol:
        without_import_paths = re.sub(r"""(?:from\s+['"][^'"]+['"]|require\(['"][^'"]+['"]\))""", "", text)
        return bool(re.search(rf"\b{re.escape(tbl.symbol)}\b", without_import_paths))
    return bool(
        re.search(
            rf"(?i)\b(?:FROM|JOIN|INTO|UPDATE|DELETE\s+FROM)\s+[\"`\[]?{re.escape(tbl.name)}\b",
            text,
        )
    )


def _label_for_files(
    src_path: str,
    dst_path: str,
    src_text: str,
    compiled_labels: list[tuple[re.Pattern[str], re.Pattern[str], str | None, str]],
) -> str:
    for from_re, to_re, contains, label in compiled_labels:
        if from_re.match(src_path) and to_re.match(dst_path):
            if not contains or contains in src_text:
                return label
    return ""


def _resolve_link_targets(
    ref: str,
    nodes: dict[str, ModelNode],
    file_owner: dict[str, str],
) -> list[str]:
    if ref in nodes:
        return [ref]
    if ref in file_owner:
        return [file_owner[ref]]
    rx = glob_to_regex(ref)
    matched = sorted({owner for path, owner in file_owner.items() if rx.match(path)})
    return matched


def build_atlas(
    model: dict,
    *,
    repo: Path | None = None,
    git_range: str | None = None,
    commits: int | None = None,
    uncommitted: bool = False,
) -> GroundedAtlas:
    root_id, nodes, leaf_rules = _parse_tree(model)
    name = str(model.get("name") or nodes[root_id].name)
    atlas = GroundedAtlas(name=name, root_id=root_id, nodes=nodes, edges=[], repo_grounded=repo is not None)

    compiled_labels: list[tuple[re.Pattern[str], re.Pattern[str], str | None, str]] = []
    for rule in model.get("labels") or []:
        compiled_labels.append(
            (
                glob_to_regex(str(rule.get("from") or "**")),
                glob_to_regex(str(rule.get("to") or "**")),
                rule.get("contains"),
                str(rule.get("label") or ""),
            )
        )

    index: RepoIndex | None = None
    if repo is not None:
        exclude = list(model.get("exclude") or [])
        index = build_repo_index(repo, exclude=exclude)
        for rel in index.files:
            placed_owner: str | None = None
            for nid, res in leaf_rules:
                if matches_any_glob(rel, res):
                    placed_owner = nid
                    break
            if placed_owner is not None:
                atlas.file_owner[rel] = placed_owner
                nodes[placed_owner].file_count += 1
            else:
                atlas.unplaced_files.append(rel)

        # 파일 수를 조상 노드로 집계한다.
        def tally(nid: str) -> int:
            node = nodes[nid]
            total = node.file_count
            for cid in node.children:
                total += tally(cid)
            node.file_count = total
            return total

        tally(root_id)

        # 외부 서비스 탐지 규칙을 미리 컴파일한다.
        ext_detectors: list[tuple[str, list[re.Pattern[str]], re.Pattern[str] | None, re.Pattern[str] | None, str]] = []
        for node in nodes.values():
            if not node.detect:
                continue
            pkg_res = [glob_to_regex(p) for p in (node.detect.get("packages") or [])]
            host_re = re.compile(node.detect["hosts"], re.IGNORECASE) if node.detect.get("hosts") else None
            text_re = re.compile(node.detect["text"]) if node.detect.get("text") else None
            label = str(node.detect.get("label") or "API")
            ext_detectors.append((node.id, pkg_res, host_re, text_re, label))

        # DB 테이블 수집 (tables: true가 붙은 datastore에 배치한다).
        all_tables: list[TableInfo] = []
        for rel in atlas.file_owner:
            text = index.sources.get(rel, "")
            if text:
                all_tables.extend(extract_tables(rel, text))

        datastores = [n for n in nodes.values() if n.kind == "datastore"]
        table_store = next((d for d in datastores if d.tables_flag), datastores[0] if datastores else None)
        if all_tables and table_store is not None:
            seen_t: dict[str, TableInfo] = {}
            for tbl in all_tables:
                if tbl.name not in seen_t:
                    seen_t[tbl.name] = tbl
            table_store.detected_tables = list(seen_t.values())
        elif all_tables:
            atlas.warnings.append(f"테이블 {len(all_tables)}개를 찾았지만 배치할 datastore 노드가 없다.")

        # 파일별 import, 외부 서비스, DB 테이블 사용 간선을 수집한다.
        for rel, src_owner in atlas.file_owner.items():
            text = index.sources.get(rel, "")
            if not text:
                continue
            local_targets, ext_pkgs = extract_imports(rel, text, index)
            for target in local_targets:
                dst_owner = atlas.file_owner.get(target)
                if dst_owner and dst_owner != src_owner:
                    label = _label_for_files(rel, target, text, compiled_labels)
                    atlas.edges.append(RawEdge(src=src_owner, dst=dst_owner, label=label))

            for ext_id, pkg_res, host_re, text_re, label in ext_detectors:
                hit = (
                    any(matches_any_glob(pkg, pkg_res) for pkg in ext_pkgs)
                    or (host_re is not None and bool(host_re.search(text)))
                    or (text_re is not None and bool(text_re.search(text)))
                )
                if hit:
                    atlas.used_externals.add(ext_id)
                    atlas.edges.append(RawEdge(src=src_owner, dst=ext_id, label=label))

            if table_store is not None and table_store.detected_tables and src_owner != table_store.id:
                for tbl in table_store.detected_tables:
                    if tbl.file == rel:
                        continue
                    if _references_table(text, tbl):
                        atlas.table_users.setdefault(tbl.name, set()).add(src_owner)
                        label = _label_for_files(rel, tbl.file, text, compiled_labels) or "SQL"
                        atlas.edges.append(RawEdge(src=src_owner, dst=table_store.id, label=label))

        # 빈 그룹·미사용 외부 서비스 경고를 모은다.
        owned_counts: dict[str, int] = {}
        for owner in atlas.file_owner.values():
            owned_counts[owner] = owned_counts.get(owner, 0) + 1
        for nid, _ in leaf_rules:
            if owned_counts.get(nid, 0) == 0:
                atlas.warnings.append(f"그룹 '{nid}'에 매칭된 파일이 없다.")
        for ext_id, _, _, _, _ in ext_detectors:
            if ext_id not in atlas.used_externals:
                atlas.warnings.append(f"외부 서비스 '{ext_id}'를 참조하는 코드가 없다.")

        # Git 변경 오버레이 계산
        if git_range or commits or uncommitted:
            git_diff = collect_git_diff(
                index.repo,
                index,
                git_range=git_range,
                commits=commits,
                uncommitted=uncommitted,
            )
            if git_diff is not None:
                _apply_git_diff(atlas, git_diff, leaf_rules, index, compiled_labels)

    # 수동 tables 선언 지원(순수 모델 모드)
    for node in nodes.values():
        if node.manual_tables and not node.detected_tables:
            for item in node.manual_tables:
                fks = [(str(fk[0]), str(fk[1])) for fk in (item.get("fks") or []) if len(fk) >= 2]
                node.detected_tables.append(
                    TableInfo(
                        name=str(item["name"]),
                        file="",
                        columns=list(item.get("columns") or []),
                        pk=list(item.get("pk") or []),
                        fks=fks,
                    )
                )

    # 명시적 links 추가 (암묵적 연결: 사용자, 웹훅, cron, HTTP 라우트 등)
    for link in model.get("links") or []:
        raw_from = str(link.get("from") or "")
        raw_to = str(link.get("to") or "")
        label = str(link.get("label") or "")
        delta = str(link.get("delta") or "").upper()
        src_ids = _resolve_link_targets(raw_from, nodes, atlas.file_owner)
        dst_ids = _resolve_link_targets(raw_to, nodes, atlas.file_owner)
        for sid in src_ids:
            for did in dst_ids:
                if sid != did:
                    atlas.edges.append(RawEdge(src=sid, dst=did, label=label, delta=delta))
                    if nodes[sid].kind == "external":
                        atlas.used_externals.add(sid)
                    if nodes[did].kind == "external":
                        atlas.used_externals.add(did)

    return atlas


def _apply_git_diff(
    atlas: GroundedAtlas,
    git_diff: GitDiffFacts,
    leaf_rules: list[tuple[str, list[re.Pattern[str]]]],
    index: RepoIndex,
    compiled_labels: list[tuple[re.Pattern[str], re.Pattern[str], str | None, str]],
) -> None:
    atlas.diff_label = git_diff.label

    def owner_for_path(path: str) -> str | None:
        if path in atlas.file_owner:
            return atlas.file_owner[path]
        for nid, res in leaf_rules:
            if matches_any_glob(path, res):
                return nid
        return None

    def record_change(nid: str, ch: FileChange) -> None:
        cur: str | None = nid
        while cur is not None:
            d = atlas.deltas.setdefault(cur, NodeDelta())
            d.files += 1
            d.added += ch.added
            d.removed += ch.removed
            d.statuses.add(ch.status)
            cur = atlas.nodes[cur].parent

    for ch in git_diff.files:
        owner = owner_for_path(ch.path) or (owner_for_path(ch.prev_path) if ch.prev_path else None)
        if owner is None:
            atlas.off_map_changes += 1
        else:
            record_change(owner, ch)

    for src_path, dst_path in git_diff.added_edges:
        s_owner = owner_for_path(src_path)
        d_owner = owner_for_path(dst_path)
        if s_owner and d_owner and s_owner != d_owner:
            label = _label_for_files(src_path, dst_path, index.sources.get(src_path, ""), compiled_labels)
            atlas.edges.append(RawEdge(src=s_owner, dst=d_owner, label=label, delta="NEW"))

    for src_path, dst_path in git_diff.removed_edges:
        s_owner = owner_for_path(src_path)
        d_owner = owner_for_path(dst_path)
        if s_owner and d_owner and s_owner != d_owner:
            label = _label_for_files(src_path, dst_path, "", compiled_labels)
            atlas.edges.append(RawEdge(src=s_owner, dst=d_owner, label=label, delta="DEL"))


def _ancestors(nodes: dict[str, ModelNode], nid: str) -> list[str]:
    chain: list[str] = []
    cur: str | None = nid
    while cur is not None:
        chain.append(cur)
        cur = nodes[cur].parent
    return chain


def _is_under_quiet(nodes: dict[str, ModelNode], nid: str, allow_id: str | None = None) -> bool:
    for anc in _ancestors(nodes, nid):
        if anc == allow_id:
            return False
        if nodes[anc].quiet:
            return True
    return False


def _lift_to_visible(nodes: dict[str, ModelNode], nid: str, visible: set[str]) -> str | None:
    for anc in _ancestors(nodes, nid):
        if anc in visible:
            return anc
    return None


def rollup_edges(
    atlas: GroundedAtlas,
    visible: set[str],
    *,
    allow_quiet_id: str | None = None,
) -> list[DisplayEdge]:
    """하위 노드 간선을 현재 보이는 상자 집합으로 롤업하고 라벨·변경 배지를 합친다."""
    grouped: dict[tuple[str, str], dict[str, object]] = {}
    order: list[tuple[str, str]] = []

    for edge in atlas.edges:
        if _is_under_quiet(atlas.nodes, edge.src, allow_id=allow_quiet_id):
            continue
        if _is_under_quiet(atlas.nodes, edge.dst, allow_id=allow_quiet_id):
            continue
        vs = _lift_to_visible(atlas.nodes, edge.src, visible)
        vt = _lift_to_visible(atlas.nodes, edge.dst, visible)
        if not vs or not vt or vs == vt:
            continue
        key = (vs, vt)
        if key not in grouped:
            grouped[key] = {"labels": [], "deltas": set()}
            order.append(key)
        bucket = grouped[key]
        labels: list[str] = bucket["labels"]  # type: ignore[assignment]
        deltas: set[str] = bucket["deltas"]  # type: ignore[assignment]
        if edge.label and edge.label not in labels:
            labels.append(edge.label)
        if edge.delta:
            deltas.add(edge.delta)

    result: list[DisplayEdge] = []
    for vs, vt in order:
        bucket = grouped[(vs, vt)]
        labels = bucket["labels"]  # type: ignore[assignment]
        deltas = bucket["deltas"]  # type: ignore[assignment]
        label = ", ".join(labels[:2]) if labels else "calls"
        delta = "NEW" if "NEW" in deltas else ("DEL" if "DEL" in deltas else "")
        result.append(
            DisplayEdge(
                src_id=vs,
                dst_id=vt,
                src_name=atlas.nodes[vs].name,
                dst_name=atlas.nodes[vt].name,
                label=label,
                delta=delta,
            )
        )
    return result


def layer_nodes(
    node_ids: Sequence[str],
    edges: Sequence[DisplayEdge],
    datastore_ids: set[str],
) -> list[list[str]]:
    """방향 간선을 따라 위상 계층(진입 -> 내부 -> 저장소)으로 노드를 나눈다."""
    non_ds = [nid for nid in node_ids if nid not in datastore_ids]
    ds = [nid for nid in node_ids if nid in datastore_ids]

    layers: list[list[str]] = []
    if non_ds:
        non_ds_set = set(non_ds)
        order_idx = {nid: idx for idx, nid in enumerate(non_ds)}
        level = {nid: 0 for nid in non_ds}
        internal_edges = [e for e in edges if e.src_id in non_ds_set and e.dst_id in non_ds_set]
        max_depth = max(0, len(non_ds) - 1)
        for _ in range(len(non_ds)):
            changed = False
            for e in internal_edges:
                # 순환 간선이 있을 때는 모델 순서를 우선해 무한 상승을 막는다.
                if level[e.dst_id] <= level[e.src_id] and level[e.src_id] < max_depth:
                    if order_idx[e.src_id] < order_idx[e.dst_id] or level[e.dst_id] == 0:
                        level[e.dst_id] = level[e.src_id] + 1
                        changed = True
            if not changed:
                break

        by_level: dict[int, list[str]] = {}
        for nid in non_ds:
            by_level.setdefault(level[nid], []).append(nid)
        for lv in sorted(by_level):
            layers.append(by_level[lv])

    if ds:
        layers.append(ds)

    return layers


def _render_box(
    lines: Sequence[str],
    *,
    min_width: int = 12,
    max_width: int = 34,
    style: BoxStyle = ASCII_STYLE,
) -> list[str]:
    inner_cap = max(4, max_width - 4)
    clipped = [truncate_width(line, inner_cap) for line in lines]
    content_w = max([min_width - 4] + [display_width(line) for line in clipped])
    top = style.tl + (style.h * (content_w + 2)) + style.tr
    bot = style.bl + (style.h * (content_w + 2)) + style.br
    body = [f"{style.v} {pad_right(line, content_w)} {style.v}" for line in clipped]
    return [top, *body, bot]


def _layout_boxes(boxes: Sequence[list[str]], max_row_width: int, gap: int = 2) -> list[str]:
    """상자 목록을 최대 폭 안에 가로로 배치하고, 넘치면 다음 행으로 줄바꿈한다."""
    if not boxes:
        return []
    rows: list[list[list[str]]] = []
    cur_row: list[list[str]] = []
    cur_w = 0
    for box in boxes:
        bw = display_width(box[0])
        needed = bw if not cur_row else cur_w + gap + bw
        if cur_row and needed > max_row_width:
            rows.append(cur_row)
            cur_row = [box]
            cur_w = bw
        else:
            cur_row.append(box)
            cur_w = needed
    if cur_row:
        rows.append(cur_row)

    out_lines: list[str] = []
    spacer = " " * gap
    for r_idx, row in enumerate(rows):
        if r_idx > 0:
            out_lines.append("")
        max_h = max(len(b) for b in row)
        padded_row: list[list[str]] = []
        for b in row:
            bw = display_width(b[0])
            if len(b) < max_h:
                # 박스 높이 차이는 하단 테두리 바로 위에 빈 본문 줄을 채워 시각적 정렬을 유지한다.
                v = b[1][0]
                empty_inner = v + (" " * (bw - 2)) + v
                b = b[:-1] + [empty_inner] * (max_h - len(b)) + [b[-1]]
            padded_row.append(b)
        for line_idx in range(max_h):
            out_lines.append(spacer.join(b[line_idx] for b in padded_row))
    return out_lines


def _wrap_frame(
    title: str,
    body_lines: Sequence[str],
    *,
    frame_width: int,
    footer_lines: Sequence[str] = (),
    style: BoxStyle = ASCII_STYLE,
) -> list[str]:
    inner_w = frame_width - 4
    top = style.tl + (style.h * (frame_width - 2)) + style.tr
    bot = style.bl + (style.h * (frame_width - 2)) + style.br
    title_line = f"{style.v} {pad_right(truncate_width(title, inner_w), inner_w)} {style.v}"

    out = [top, title_line]
    for raw in body_lines:
        content = truncate_width(f"  {raw}" if raw else "", inner_w)
        out.append(f"{style.v} {pad_right(content, inner_w)} {style.v}")
    for raw in footer_lines:
        content = truncate_width(f"  {raw}", inner_w)
        out.append(f"{style.v} {pad_right(content, inner_w)} {style.v}")
    out.append(bot)
    return out


def _format_edge_lines(edges: Sequence[DisplayEdge], max_line_width: int) -> list[str]:
    """같은 (출발, 라벨, 변경상태) 간선을 묶어 읽기 쉬운 한 줄 표기로 만든다."""
    grouped: dict[tuple[str, str, str], list[str]] = {}
    order: list[tuple[str, str, str]] = []
    for e in edges:
        key = (e.src_name, e.label, e.delta)
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        if e.dst_name not in grouped[key]:
            grouped[key].append(e.dst_name)

    lines: list[str] = []
    for src_name, label, delta in order:
        targets = grouped[(src_name, label, delta)]
        suffix = f"  [{delta}]" if delta else ""
        arrow = f"--{label}-->" if label else "-->"
        combined = f"{src_name} {arrow} {', '.join(targets)}{suffix}"
        if display_width(combined) <= max_line_width:
            lines.append(combined)
        else:
            for dst_name in targets:
                lines.append(truncate_width(f"{src_name} {arrow} {dst_name}{suffix}", max_line_width))
    return lines


def _render_gateway_strip(
    down_edges: Sequence[DisplayEdge],
    up_edges: Sequence[DisplayEdge],
    *,
    max_width: int,
    indent: int = 6,
    style: BoxStyle = ASCII_STYLE,
) -> list[str]:
    if not down_edges and not up_edges:
        return []
    pad = " " * indent
    both = bool(down_edges and up_edges)
    stem_w = 4 if both else 1
    text_budget = max(20, max_width - indent - stem_w - 2)
    edge_lines = _format_edge_lines(list(down_edges) + list(up_edges), text_budget)

    if both:
        out: list[str] = []
        for idx, line in enumerate(edge_lines):
            if idx == 0:
                glyph = f"{style.v}  {style.up}"
            elif idx == len(edge_lines) - 1:
                glyph = f"{style.down}  {style.v}"
            else:
                glyph = f"{style.v}  {style.v}"
            out.append(f"{pad}{glyph}  {line}")
        if len(edge_lines) == 1:
            out.append(f"{pad}{style.down}  {style.v}")
        return out

    if up_edges:
        out = [f"{pad}{style.up}  {edge_lines[0]}"]
        for line in edge_lines[1:]:
            out.append(f"{pad}{style.v}  {line}")
        return out

    out = [f"{pad}{style.v}  {line}" for line in edge_lines]
    out.append(f"{pad}{style.down}")
    return out


def _node_box_lines(atlas: GroundedAtlas, nid: str, *, show_file_count: bool = True) -> list[str]:
    node = atlas.nodes[nid]
    title = f"(DB) {node.name}" if node.kind == "datastore" else node.name
    delta = atlas.deltas.get(nid)
    if delta and delta.touched:
        # 변경된 상자만 2줄로 강조해 diff 뷰에서 변경 지점이 즉시 눈에 띄게 한다.
        return [title, delta.badge()]
    if node.kind == "datastore" and node.detected_tables:
        return [f"{title} ({len(node.detected_tables)} tbl)"]
    if show_file_count and atlas.repo_grounded and node.file_count > 0:
        return [f"{title} ({node.file_count}f)"]
    return [title]


def _render_legend(atlas: GroundedAtlas, node_ids: Sequence[str], max_width: int) -> list[str]:
    items = [atlas.nodes[nid] for nid in node_ids if nid in atlas.nodes and atlas.nodes[nid].summary]
    if not items:
        return []
    name_w = min(20, max(display_width(n.name) for n in items))
    lines = ["", "Legend:"]
    for node in items:
        prefix = f"  {pad_right(truncate_width(node.name, name_w), name_w)} : "
        avail = max(16, max_width - display_width(prefix))
        lines.append(prefix + truncate_width(node.summary, avail))
    return lines


def render_containers_view(
    atlas: GroundedAtlas,
    *,
    max_width: int = DEFAULT_MAX_WIDTH,
    unicode_box: bool = False,
    include_legend: bool = True,
) -> str:
    style = UNICODE_STYLE if unicode_box else ASCII_STYLE
    root = atlas.nodes[atlas.root_id]

    actors = [cid for cid in root.children if atlas.nodes[cid].kind == "actor"]
    systems = [cid for cid in root.children if atlas.nodes[cid].kind == "system"]

    # 외부 서비스 수집 (outside 그룹 하위 또는 직속 external)
    externals: list[str] = []
    for cid in root.children:
        cnode = atlas.nodes[cid]
        if cnode.kind == "outside":
            externals.extend(cnode.children)
        elif cnode.kind == "external":
            externals.append(cid)
    if atlas.repo_grounded:
        active_externals = [eid for eid in externals if eid in atlas.used_externals]
        if active_externals:
            externals = active_externals

    # 시스템 컨테이너 수집 (system 노드가 없으면 world 직속 container/datastore 사용)
    if systems:
        primary_sys = atlas.nodes[systems[0]]
        sys_title = f"System: {primary_sys.name}"
        raw_children = [cid for sid in systems for cid in atlas.nodes[sid].children]
    else:
        sys_title = f"System: {atlas.name}"
        raw_children = [
            cid for cid in root.children if atlas.nodes[cid].kind not in ("actor", "outside", "external")
        ]

    quiet_nodes = [cid for cid in raw_children if atlas.nodes[cid].quiet]
    containers = [cid for cid in raw_children if not atlas.nodes[cid].quiet]
    datastore_ids = {cid for cid in containers if atlas.nodes[cid].kind == "datastore"}

    visible = set(actors) | set(containers) | set(externals)
    edges = rollup_edges(atlas, visible)

    actor_set = set(actors)
    container_set = set(containers)
    ext_set = set(externals)

    actor_down = [e for e in edges if e.src_id in actor_set and e.dst_id in container_set]
    actor_up = [e for e in edges if e.src_id in container_set and e.dst_id in actor_set]
    ext_down = [e for e in edges if e.src_id in container_set and e.dst_id in ext_set]
    ext_up = [e for e in edges if e.src_id in ext_set and e.dst_id in container_set]
    internal_edges = [e for e in edges if e.src_id in container_set and e.dst_id in container_set]

    inner_budget = max(36, max_width - 8)
    layers = layer_nodes(containers, internal_edges, datastore_ids)
    layer_of = {nid: idx for idx, layer in enumerate(layers) for nid in layer}

    body_lines: list[str] = []
    emitted_internal: set[tuple[str, str]] = set()
    for idx, layer in enumerate(layers):
        boxes = [
            _render_box(_node_box_lines(atlas, nid), min_width=14, max_width=min(28, inner_budget), style=style)
            for nid in layer
        ]
        body_lines.extend(_layout_boxes(boxes, inner_budget))

        if idx + 1 < len(layers):
            next_layer = set(layers[idx + 1])
            cur_layer = set(layer)
            down = [e for e in internal_edges if e.src_id in cur_layer and e.dst_id in next_layer]
            up = [e for e in internal_edges if e.src_id in next_layer and e.dst_id in cur_layer]
            for e in down + up:
                emitted_internal.add((e.src_id, e.dst_id))
            if down or up:
                body_lines.extend(_render_gateway_strip(down, up, max_width=inner_budget, indent=4, style=style))
            else:
                body_lines.append("")

    # 계층을 건너뛰거나 같은 계층 안의 연결선도 빠뜨리지 않고 표시한다.
    leftover = [e for e in internal_edges if (e.src_id, e.dst_id) not in emitted_internal]
    if leftover:
        body_lines.append("")
        body_lines.append("Links:")
        for line in _format_edge_lines(leftover, inner_budget - 2):
            body_lines.append(f"  {line}")

    footer_lines: list[str] = []
    if quiet_nodes:
        quiet_desc = ", ".join(
            f"{atlas.nodes[qid].name}" + (f" ({atlas.nodes[qid].paths[0]})" if atlas.nodes[qid].paths else "")
            for qid in quiet_nodes
        )
        footer_lines.append(f"Quiet: {quiet_desc}")

    # 프레임 폭을 본문과 게이트웨이에 맞게 타이트하면서도 여유 있게 맞춘다.
    needed_inner = max(
        [display_width(sys_title) + 2]
        + [display_width(line) + 2 for line in body_lines]
        + [display_width(line) + 2 for line in footer_lines]
    )
    frame_width = min(max_width, max(44, needed_inner + 4))

    out: list[str] = []
    if atlas.diff_label:
        header = f"Diff: {atlas.diff_label}"
        out.append(truncate_width(header, max_width))
        out.append("")

    if actors:
        actor_boxes = [
            _render_box(_node_box_lines(atlas, aid, show_file_count=False), min_width=12, max_width=24, style=style)
            for aid in actors
        ]
        for line in _layout_boxes(actor_boxes, max_width - 2):
            out.append(f"  {line}" if line else "")
        out.extend(_render_gateway_strip(actor_down, actor_up, max_width=max_width, indent=6, style=style))

    out.extend(_wrap_frame(sys_title, body_lines, frame_width=frame_width, footer_lines=footer_lines, style=style))

    if externals:
        out.extend(_render_gateway_strip(ext_down, ext_up, max_width=max_width, indent=6, style=style))
        ext_boxes = [
            _render_box(_node_box_lines(atlas, eid, show_file_count=False), min_width=12, max_width=24, style=style)
            for eid in externals
        ]
        for line in _layout_boxes(ext_boxes, max_width - 2):
            out.append(f"  {line}" if line else "")

    if include_legend:
        out.extend(_render_legend(atlas, [*actors, *containers, *quiet_nodes, *externals], max_width))

    return "\n".join(line.rstrip() for line in out).rstrip() + "\n"


def _render_datastore_drill(
    atlas: GroundedAtlas,
    target: ModelNode,
    *,
    max_width: int,
    style: BoxStyle,
    include_legend: bool,
) -> str:
    inner_budget = max(36, max_width - 8)
    body_lines: list[str] = []

    table_boxes: list[list[str]] = []
    fk_lines: list[str] = []
    for tbl in target.detected_tables:
        lines = [tbl.name]
        if tbl.pk:
            lines.append(f"PK: {', '.join(tbl.pk[:2])}")
        extra_cols = [c for c in tbl.columns if c not in tbl.pk][:3]
        if extra_cols:
            lines.append(", ".join(extra_cols))
        table_boxes.append(_render_box(lines, min_width=16, max_width=min(30, inner_budget), style=style))
        for col, ref_tbl in tbl.fks:
            fk_lines.append(f"{tbl.name}.{col} --FK--> {ref_tbl}")

    if table_boxes:
        body_lines.extend(_layout_boxes(table_boxes, inner_budget))
    else:
        body_lines.append("(no tables detected)")

    if fk_lines:
        body_lines.append("")
        body_lines.append("Relations:")
        for fk in fk_lines:
            body_lines.append(truncate_width(f"  {fk}", inner_budget))

    if atlas.table_users:
        body_lines.append("")
        body_lines.append("Used by:")
        for tname, owners in sorted(atlas.table_users.items()):
            names = ", ".join(sorted(atlas.nodes[oid].name for oid in owners if oid in atlas.nodes))
            body_lines.append(truncate_width(f"  {names} --SQL--> {tname}", inner_budget))

    needed_inner = max([display_width(f"Datastore: {target.name}") + 2] + [display_width(l) + 2 for l in body_lines])
    frame_width = min(max_width, max(44, needed_inner + 4))
    out = _wrap_frame(f"Datastore: {target.name}", body_lines, frame_width=frame_width, style=style)

    if include_legend and target.summary:
        out.extend(_render_legend(atlas, [target.id], max_width))

    return "\n".join(line.rstrip() for line in out).rstrip() + "\n"


def render_drill_view(
    atlas: GroundedAtlas,
    target_id: str,
    *,
    max_width: int = DEFAULT_MAX_WIDTH,
    unicode_box: bool = False,
    include_legend: bool = True,
) -> str:
    if target_id not in atlas.nodes:
        raise KeyError(f"대상 노드 '{target_id}'를 모델에서 찾을 수 없다.")
    style = UNICODE_STYLE if unicode_box else ASCII_STYLE
    target = atlas.nodes[target_id]

    if target.kind == "datastore" and target.detected_tables:
        return _render_datastore_drill(
            atlas,
            target,
            max_width=max_width,
            style=style,
            include_legend=include_legend,
        )

    child_ids = [cid for cid in target.children if not atlas.nodes[cid].quiet]
    quiet_children = [cid for cid in target.children if atlas.nodes[cid].quiet]
    if not child_ids:
        child_ids = [target.id]

    # 외부 컨텍스트(피어 컨테이너, 액터, 외부 서비스)와 대상 컨테이너 자체를 가시 집합에 넣어
    # 자식 그룹 대상 간선과 컨테이너 수준 간선(예: webhook)을 모두 입출력 게이트웨이에 보존한다.
    child_set = set(child_ids)
    inside_set = child_set | {target.id}
    external_visible: set[str] = set()
    for node in atlas.nodes.values():
        if node.id == target.id or node.id in child_set or target.id in _ancestors(atlas.nodes, node.id):
            continue
        if node.kind in ("actor", "container", "datastore", "external"):
            external_visible.add(node.id)

    visible = inside_set | external_visible
    edges = rollup_edges(atlas, visible, allow_quiet_id=target.id if target.quiet else None)

    incoming = [e for e in edges if e.src_id in external_visible and e.dst_id in inside_set]
    outgoing = [e for e in edges if e.src_id in inside_set and e.dst_id in external_visible]
    internal = [e for e in edges if e.src_id in child_set and e.dst_id in child_set]

    inner_budget = max(36, max_width - 8)
    layers = layer_nodes(child_ids, internal, {cid for cid in child_ids if atlas.nodes[cid].kind == "datastore"})
    body_lines: list[str] = []
    emitted_internal: set[tuple[str, str]] = set()

    for idx, layer in enumerate(layers):
        boxes = [
            _render_box(_node_box_lines(atlas, nid), min_width=14, max_width=min(28, inner_budget), style=style)
            for nid in layer
        ]
        body_lines.extend(_layout_boxes(boxes, inner_budget))
        if idx + 1 < len(layers):
            cur_l = set(layer)
            next_l = set(layers[idx + 1])
            down = [e for e in internal if e.src_id in cur_l and e.dst_id in next_l]
            up = [e for e in internal if e.src_id in next_l and e.dst_id in cur_l]
            for e in down + up:
                emitted_internal.add((e.src_id, e.dst_id))
            if down or up:
                body_lines.extend(_render_gateway_strip(down, up, max_width=inner_budget, indent=4, style=style))
            else:
                body_lines.append("")

    leftover = [e for e in internal if (e.src_id, e.dst_id) not in emitted_internal]
    if leftover:
        body_lines.append("")
        body_lines.append("Links:")
        for line in _format_edge_lines(leftover, inner_budget - 2):
            body_lines.append(f"  {line}")

    footer_lines: list[str] = []
    if quiet_children:
        footer_lines.append("Quiet: " + ", ".join(atlas.nodes[qid].name for qid in quiet_children))

    title = f"Container: {target.name}"
    if target.id in atlas.deltas and atlas.deltas[target.id].touched:
        title += f"  [{atlas.deltas[target.id].badge()}]"

    needed_inner = max(
        [display_width(title) + 2]
        + [display_width(l) + 2 for l in body_lines]
        + [display_width(l) + 2 for l in footer_lines]
    )
    frame_width = min(max_width, max(44, needed_inner + 4))

    out: list[str] = []
    if incoming:
        out.extend(_render_gateway_strip(incoming, [], max_width=max_width, indent=6, style=style))
    out.extend(_wrap_frame(title, body_lines, frame_width=frame_width, footer_lines=footer_lines, style=style))
    if outgoing:
        out.extend(_render_gateway_strip(outgoing, [], max_width=max_width, indent=6, style=style))

    if include_legend:
        out.extend(_render_legend(atlas, [*child_ids, *quiet_children], max_width))

    return "\n".join(line.rstrip() for line in out).rstrip() + "\n"


def render_diff_view(
    atlas: GroundedAtlas,
    *,
    max_width: int = DEFAULT_MAX_WIDTH,
    unicode_box: bool = False,
    include_legend: bool = True,
) -> str:
    """전체 컨테이너 변경 지도와 변경이 발생한 컨테이너의 드릴다운을 차례로 렌더링한다."""
    sections: list[str] = [
        render_containers_view(
            atlas,
            max_width=max_width,
            unicode_box=unicode_box,
            include_legend=include_legend,
        ).rstrip()
    ]

    touched_containers = [
        node
        for node in atlas.nodes.values()
        if node.kind == "container"
        and node.children
        and node.id in atlas.deltas
        and atlas.deltas[node.id].touched
    ]
    for container in touched_containers:
        sections.append(
            render_drill_view(
                atlas,
                container.id,
                max_width=max_width,
                unicode_box=unicode_box,
                include_legend=include_legend,
            ).rstrip()
        )

    if atlas.off_map_changes:
        sections[-1] += f"\n\nOff-map changes (tests/config/excluded): {atlas.off_map_changes} file(s)"

    return "\n---\n".join(sections) + "\n"


def print_summary(atlas: GroundedAtlas) -> None:
    print(
        f"Atlas '{atlas.name}': placed={len(atlas.file_owner)}, unplaced={len(atlas.unplaced_files)}, "
        f"raw_edges={len(atlas.edges)}",
        file=sys.stderr,
    )
    if atlas.unplaced_files:
        preview = ", ".join(atlas.unplaced_files[:15])
        more = f" (+{len(atlas.unplaced_files) - 15})" if len(atlas.unplaced_files) > 15 else ""
        print(f"  unplaced: {preview}{more}", file=sys.stderr)
    for warn in atlas.warnings:
        print(f"  warning: {warn}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Atlas 스타일 JSON 모델을 ASCII 시스템 구조 다이어그램으로 렌더링한다."
    )
    parser.add_argument("model", help="Atlas JSON 모델 파일 경로")
    parser.add_argument(
        "--view",
        choices=("containers", "drill", "diff"),
        default="containers",
        help="렌더링할 뷰(기본 containers)",
    )
    parser.add_argument("--target", help="--view drill에서 확대할 컨테이너·저장소 ID")
    parser.add_argument("--repo", help="실제 import·테이블·git 변경을 반영할 저장소 루트 경로")
    git_group = parser.add_mutually_exclusive_group()
    git_group.add_argument("--git-range", help="변경 오버레이에 쓸 git 범위(예: main..HEAD)")
    git_group.add_argument("--commits", type=int, help="최근 N개 커밋의 변경을 오버레이한다.")
    git_group.add_argument("--uncommitted", action="store_true", help="HEAD 대비 현재 워킹 트리 변경을 오버레이한다.")
    parser.add_argument("--max-width", type=int, default=DEFAULT_MAX_WIDTH, help="최대 출력 폭(기본 88칸)")
    parser.add_argument("--unicode", action="store_true", help="ASCII(+-|) 대신 유니코드 상자 선(┌─│)을 사용한다.")
    parser.add_argument("--no-legend", action="store_true", help="하단 Legend 절을 생략한다.")
    parser.add_argument("--summary", action="store_true", help="미배치 파일·경고 요약을 stderr에 출력한다.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    model_path = Path(args.model).resolve()
    if not model_path.is_file():
        print(f"모델 파일을 찾을 수 없다: {model_path}", file=sys.stderr)
        return 2

    model = load_model(model_path)
    repo_path: Path | None = None
    if args.repo:
        repo_path = Path(args.repo).resolve()
    elif model.get("repo"):
        repo_path = (model_path.parent / str(model["repo"])).resolve()

    if repo_path is not None and not repo_path.is_dir():
        print(f"저장소 디렉터리를 찾을 수 없다: {repo_path}", file=sys.stderr)
        return 2

    if args.view == "drill" and not args.target:
        print("--view drill에는 --target <노드 ID>가 필요하다.", file=sys.stderr)
        return 2

    atlas = build_atlas(
        model,
        repo=repo_path,
        git_range=args.git_range,
        commits=args.commits,
        uncommitted=args.uncommitted,
    )
    if args.summary:
        print_summary(atlas)

    try:
        if args.view == "containers":
            output = render_containers_view(
                atlas,
                max_width=args.max_width,
                unicode_box=args.unicode,
                include_legend=not args.no_legend,
            )
        elif args.view == "drill":
            output = render_drill_view(
                atlas,
                args.target,
                max_width=args.max_width,
                unicode_box=args.unicode,
                include_legend=not args.no_legend,
            )
        else:
            output = render_diff_view(
                atlas,
                max_width=args.max_width,
                unicode_box=args.unicode,
                include_legend=not args.no_legend,
            )
    except KeyError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
