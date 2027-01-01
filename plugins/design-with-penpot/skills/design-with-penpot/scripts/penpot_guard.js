/**
 * Penpot MCP 실행 스크립트와 로컬 Node.js 회귀 테스트에서 함께 쓰는 레이아웃 검수 유틸리티다.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  if (root && typeof root === 'object') {
    root.penpotGuard = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const MAX_NAME_LENGTH = 60;
  // Penpot LibraryComponent.annotation 상한이 300자라 여유를 두고 자른다.
  const MAX_ANNOTATION_LENGTH = 295;

  function cleanText(value) {
    if (value === null || value === undefined) {
      return '';
    }
    return String(value)
      .replace(/[\r\n\t\0`]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function safeShapeName(raw, fallback = 'Shape') {
    const cleaned = cleanText(raw).slice(0, MAX_NAME_LENGTH);
    if (cleaned.length > 0) {
      return cleaned;
    }
    const safeFallback = cleanText(fallback).slice(0, MAX_NAME_LENGTH);
    return safeFallback.length > 0 ? safeFallback : 'Shape';
  }

  function splitComponentSpec(fullName) {
    const parts = String(fullName ?? '')
      .split('/')
      .map((segment) => cleanText(segment).slice(0, MAX_NAME_LENGTH))
      .filter((segment) => segment.length > 0);
    if (parts.length === 0) {
      throw new Error('Component fullName must contain at least one valid segment.');
    }
    const name = parts[parts.length - 1];
    const path = parts.length > 1 ? parts.slice(0, -1).join(' / ') : '';
    const boardName = path ? `${path} / ${name}` : name;
    return { path, name, boardName };
  }

  function registerLibraryComponent(penpot, board, fullName, annotation = null) {
    const spec = splitComponentSpec(fullName);
    board.name = spec.boardName;
    const component = penpot.library.local.createComponent([board]);
    // Penpot components/v2가 board.name의 슬래시를 이미 path로 분리하므로 path와 name을 각각 덮어쓴다.
    component.path = spec.path;
    component.name = spec.name;
    const cleanNote = String(annotation ?? '')
      .replace(/[\r\n\t\0]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
    component.annotation = cleanNote.length > 0 ? cleanNote.slice(0, MAX_ANNOTATION_LENGTH) : null;
    return component;
  }

  function auditComponentPaths(components) {
    const issues = [];
    for (const comp of components || []) {
      const path = String(comp.path ?? '').trim();
      const name = String(comp.name ?? '').trim();
      const segments = path
        ? path.split('/').map((s) => s.trim()).filter(Boolean)
        : [];
      const hasAdjacentDuplicate = segments.some((seg, idx) => idx > 0 && seg === segments[idx - 1]);
      if (hasAdjacentDuplicate) {
        issues.push({
          id: comp.id ?? null,
          path,
          name,
          reason: 'duplicate-path-segment',
        });
      } else if (!path && name.includes('/')) {
        issues.push({
          id: comp.id ?? null,
          path,
          name,
          reason: 'unsplit-slash-in-name',
        });
      }
    }
    return issues;
  }

  function resetSectionAndComponents(penpot, page, options = {}) {
    const sectionPrefixes = options.sectionPrefixes || [];
    const componentPaths = new Set(options.componentPaths || []);
    const componentPrefixes = options.componentPrefixes || [];

    let removedBoards = 0;
    for (const child of [...(page?.root?.children || [])]) {
      const title = String(child.name ?? '');
      if (sectionPrefixes.some((prefix) => title.startsWith(prefix))) {
        child.remove();
        removedBoards += 1;
      }
    }

    let removedComponents = 0;
    for (const comp of [...(penpot?.library?.local?.components || [])]) {
      const topPath = String(comp.path ?? '').split('/')[0].trim();
      const fullLabel = comp.path ? `${comp.path} / ${comp.name}` : String(comp.name ?? '');
      if (
        (topPath && componentPaths.has(topPath)) ||
        componentPrefixes.some((prefix) => fullLabel.startsWith(prefix))
      ) {
        comp.remove();
        removedComponents += 1;
      }
    }

    return { removedBoards, removedComponents };
  }

  function isVisibleShape(shape) {
    if (!shape) return false;
    if (shape.visible === false || shape.hidden === true) return false;
    return true;
  }

  function inspectBoardLayout(rootBoard, options = {}) {
    // Penpot 텍스트 박스 메트릭의 1~2px 반올림 오차로 인한 오탐을 피한다.
    const tolerancePx = Number.isFinite(options.tolerancePx) ? options.tolerancePx : 2;
    const textClipped = [];
    const siblingTextOverlaps = [];

    function walk(container) {
      if (!isVisibleShape(container)) return;
      const children = (container.children || []).filter(isVisibleShape);

      const directTexts = children.filter((ch) => ch.type === 'text');
      for (let i = 0; i < directTexts.length; i += 1) {
        for (let j = i + 1; j < directTexts.length; j += 1) {
          const a = directTexts[i];
          const b = directTexts[j];
          const overlapW =
            Math.min(a.parentX + a.width, b.parentX + b.width) - Math.max(a.parentX, b.parentX);
          const overlapH =
            Math.min(a.parentY + a.height, b.parentY + b.height) - Math.max(a.parentY, b.parentY);
          if (overlapW > tolerancePx && overlapH > tolerancePx) {
            siblingTextOverlaps.push({
              parentId: container.id ?? null,
              parentName: container.name ?? '',
              pair: [a.id ?? null, b.id ?? null],
              texts: [
                String(a.characters ?? a.name ?? '').slice(0, 36),
                String(b.characters ?? b.name ?? '').slice(0, 36),
              ],
              overlapW: Math.round(overlapW),
              overlapH: Math.round(overlapH),
            });
          }
        }
      }

      for (const child of children) {
        if (
          child.type === 'text' &&
          container.id !== rootBoard.id &&
          container.type === 'board' &&
          container.clipContent !== false
        ) {
          const right = child.parentX + child.width;
          const bottom = child.parentY + child.height;
          if (
            child.parentX < -tolerancePx ||
            child.parentY < -tolerancePx ||
            right > container.width + tolerancePx ||
            bottom > container.height + tolerancePx
          ) {
            textClipped.push({
              id: child.id ?? null,
              text: String(child.characters ?? child.name ?? '').slice(0, 48),
              parentId: container.id ?? null,
              parentName: container.name ?? '',
              parentWidth: Math.round(container.width),
              parentHeight: Math.round(container.height),
              right: Math.round(right),
              bottom: Math.round(bottom),
            });
          }
        }
        if (child.children && child.children.length > 0) {
          walk(child);
        }
      }
    }

    if (rootBoard) {
      walk(rootBoard);
    }

    return {
      ok: textClipped.length === 0 && siblingTextOverlaps.length === 0,
      textClipped,
      siblingTextOverlaps,
    };
  }

  const SYNTHETIC_ID_RE = /\b(?:TXN|ORD|USR|ITEM|INV|ACC|TASK|TICKET)-\d{2,}\b/;
  const PLACEHOLDER_FILLER_RE = /\b(?:lorem ipsum|john doe|jane doe|acme corp|foo bar)\b/i;
  const SPACED_EM_DASH_RE = /\S\s+—\s+\S/;
  const STANDALONE_ALL_CAPS_RE = /^(?:[A-Z]{6,}|[A-Z]{2,}(?:\s+(?:&|[A-Z]{2,}))+)$/;

  function getEffectiveRadius(shape) {
    if (!shape) return 0;
    if (Number.isFinite(shape.borderRadius) && shape.borderRadius > 0) {
      return shape.borderRadius;
    }
    return Math.max(
      shape.borderRadiusTopLeft || 0,
      shape.borderRadiusTopRight || 0,
      shape.borderRadiusBottomRight || 0,
      shape.borderRadiusBottomLeft || 0,
    );
  }

  function isPillOrCircle(shape, radius) {
    const w = Number(shape?.width) || 0;
    const h = Number(shape?.height) || 0;
    const minSide = Math.min(w, h);
    return minSide > 0 && radius >= minSide / 2 - 1;
  }

  function horizontalOverlapRatio(a, b) {
    const ax = Number(a.parentX) || 0;
    const bx = Number(b.parentX) || 0;
    const aw = Number(a.width) || 0;
    const bw = Number(b.width) || 0;
    const minW = Math.min(aw, bw);
    if (minW <= 0) return 0;
    const overlap = Math.min(ax + aw, bx + bw) - Math.max(ax, bx);
    return overlap / minW;
  }

  function auditVisualCraft(rootBoard, options = {}) {
    const minKeylineDriftPx = Number.isFinite(options.minKeylineDriftPx)
      ? options.minKeylineDriftPx
      : 3;
    const maxKeylineDriftPx = Number.isFinite(options.maxKeylineDriftPx)
      ? options.maxKeylineDriftPx
      : 9;
    const allCapsHeaderThreshold = Number.isFinite(options.allCapsHeaderThreshold)
      ? options.allCapsHeaderThreshold
      : 3;

    const nestedRadiusPinch = [];
    const nearMissKeylines = [];
    const irregularStackGaps = [];
    const aiCopySmells = [];

    function walk(container) {
      if (!isVisibleShape(container)) return;
      const children = (container.children || []).filter(isVisibleShape);
      const hasAutoLayout = Boolean(container.flex || container.grid);

      // 1. 동심원 모서리 반경 검사 (알약 배지·원형 아바타 제외)
      if (container.type === 'board') {
        const parentRadius = getEffectiveRadius(container);
        if (parentRadius > 0 && !isPillOrCircle(container, parentRadius)) {
          for (const child of children) {
            if (child.type !== 'board' && child.type !== 'rectangle') continue;
            const childRadius = getEffectiveRadius(child);
            if (childRadius <= 0 || isPillOrCircle(child, childRadius)) continue;
            const leftInset = Number(child.parentX) || 0;
            const topInset = Number(child.parentY) || 0;
            const rightInset = (Number(container.width) || 0) - (leftInset + (Number(child.width) || 0));
            const bottomInset = (Number(container.height) || 0) - (topInset + (Number(child.height) || 0));
            if (leftInset < 0 || topInset < 0 || rightInset < 0 || bottomInset < 0) continue;
            const minInset = Math.min(leftInset, topInset, rightInset, bottomInset);
            if (minInset >= 2 && minInset <= parentRadius + 8 && childRadius >= parentRadius) {
              nestedRadiusPinch.push({
                parentId: container.id ?? null,
                parentName: container.name ?? '',
                childId: child.id ?? null,
                childName: child.name ?? '',
                parentRadius: Math.round(parentRadius),
                childRadius: Math.round(childRadius),
                insetPx: Math.round(minInset),
                recommendedMaxRadius: Math.max(4, Math.round(parentRadius - minInset)),
              });
            }
          }
        }
      }

      // 2. 수작업 배치 컨테이너의 수직 키라인 흔들림(3~9px) 및 세로 스택 간격 리듬 검사
      if (!hasAutoLayout) {
        for (let i = 0; i < children.length; i += 1) {
          for (let j = i + 1; j < children.length; j += 1) {
            const a = children[i];
            const b = children[j];
            if (a.type !== b.type || (a.type !== 'text' && a.type !== 'board')) continue;
            const ay = Number(a.parentY) || 0;
            const by = Number(b.parentY) || 0;
            const ah = Number(a.height) || 0;
            const bh = Number(b.height) || 0;
            const verticallySeparated = ay + ah <= by + 2 || by + bh <= ay + 2;
            if (!verticallySeparated) continue;
            if (a.type === 'board' && Math.abs((Number(a.width) || 0) - (Number(b.width) || 0)) > 24) {
              continue;
            }
            const dx = Math.abs((Number(a.parentX) || 0) - (Number(b.parentX) || 0));
            if (dx >= minKeylineDriftPx && dx <= maxKeylineDriftPx) {
              nearMissKeylines.push({
                parentId: container.id ?? null,
                parentName: container.name ?? '',
                pair: [a.id ?? null, b.id ?? null],
                names: [
                  String(a.characters ?? a.name ?? '').slice(0, 36),
                  String(b.characters ?? b.name ?? '').slice(0, 36),
                ],
                driftPx: Math.round(dx),
              });
            }
          }
        }

        const boardRows = children
          .filter((ch) => ch.type === 'board')
          .slice()
          .sort((a, b) => (Number(a.parentY) || 0) - (Number(b.parentY) || 0));
        const stackEdges = [];
        for (let i = 0; i + 1 < boardRows.length; i += 1) {
          const curr = boardRows[i];
          const next = boardRows[i + 1];
          if (horizontalOverlapRatio(curr, next) < 0.5) continue;
          const gap = Math.round(
            (Number(next.parentY) || 0) - ((Number(curr.parentY) || 0) + (Number(curr.height) || 0)),
          );
          if (gap > 0 && gap <= 80) {
            stackEdges.push({ curr, next, gap });
          }
        }
        if (stackEdges.length >= 2) {
          for (const edge of stackEdges) {
            const offGrid = (edge.gap > 12 && edge.gap % 4 !== 0) || (edge.gap <= 12 && edge.gap % 2 !== 0);
            if (offGrid) {
              irregularStackGaps.push({
                parentId: container.id ?? null,
                parentName: container.name ?? '',
                kind: 'off-grid-gap',
                between: [edge.curr.name ?? '', edge.next.name ?? ''],
                gapPx: edge.gap,
              });
            }
          }
          for (let i = 0; i + 1 < stackEdges.length; i += 1) {
            const e1 = stackEdges[i];
            const e2 = stackEdges[i + 1];
            if (e1.next !== e2.curr) continue;
            const h1 = Number(e1.curr.height) || 0;
            const h2 = Number(e1.next.height) || 0;
            const h3 = Number(e2.next.height) || 0;
            const sameRowHeight = Math.abs(h1 - h2) <= 4 && Math.abs(h2 - h3) <= 4;
            const gapDiff = Math.abs(e1.gap - e2.gap);
            if (sameRowHeight && gapDiff >= 2 && gapDiff <= 7) {
              irregularStackGaps.push({
                parentId: container.id ?? null,
                parentName: container.name ?? '',
                kind: 'inconsistent-row-gap',
                boards: [e1.curr.name ?? '', e1.next.name ?? '', e2.next.name ?? ''],
                gapsPx: [e1.gap, e2.gap],
              });
            }
          }
        }
      }

      // 3. AI 생성 시안 상투 문구 및 과도한 ALL-CAPS 섹션 헤더 검사
      const allCapsTexts = [];
      for (const child of children) {
        if (child.type === 'text') {
          const raw = String(child.characters ?? '').trim();
          if (SYNTHETIC_ID_RE.test(raw)) {
            aiCopySmells.push({ id: child.id ?? null, text: raw.slice(0, 48), kind: 'synthetic-id' });
          }
          if (PLACEHOLDER_FILLER_RE.test(raw)) {
            aiCopySmells.push({ id: child.id ?? null, text: raw.slice(0, 48), kind: 'placeholder-filler' });
          }
          if (SPACED_EM_DASH_RE.test(raw)) {
            aiCopySmells.push({ id: child.id ?? null, text: raw.slice(0, 48), kind: 'em-dash-boilerplate' });
          }
          if (STANDALONE_ALL_CAPS_RE.test(raw)) {
            allCapsTexts.push(raw);
          }
        }
        if (child.children && child.children.length > 0) {
          walk(child);
        }
      }
      if (allCapsTexts.length >= allCapsHeaderThreshold) {
        aiCopySmells.push({
          id: container.id ?? null,
          parentName: container.name ?? '',
          text: allCapsTexts.join(', ').slice(0, 60),
          kind: 'overused-all-caps-headers',
        });
      }
    }

    if (rootBoard) {
      walk(rootBoard);
    }

    return {
      ok:
        nestedRadiusPinch.length === 0 &&
        nearMissKeylines.length === 0 &&
        irregularStackGaps.length === 0 &&
        aiCopySmells.length === 0,
      nestedRadiusPinch,
      nearMissKeylines,
      irregularStackGaps,
      aiCopySmells,
    };
  }

  return {
    safeShapeName,
    splitComponentSpec,
    registerLibraryComponent,
    auditComponentPaths,
    resetSectionAndComponents,
    inspectBoardLayout,
    auditVisualCraft,
  };
});
