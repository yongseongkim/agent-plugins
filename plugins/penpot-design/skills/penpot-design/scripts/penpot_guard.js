/**
 * Penpot MCP 실행 스크립트와 로컬 Node.js 회귀 테스트에서 함께 쓰는 가드·검수 유틸리티다.
 * - safeShapeName: 제어문자·백틱으로 인한 Penpot `:name` 검증 실패와 저장 롤백을 막는다.
 * - registerLibraryComponent / auditComponentPaths: `Category / Category` 폴더 중복과 300자 초과 설명 오류를 막는다.
 * - resetSectionAndComponents: 재실행 시 같은 보드·컴포넌트 상태로 수렴시킨다.
 * - inspectBoardLayout: clipContent 보드 밖 텍스트 잘림과 형제 텍스트 겹침을 검출한다.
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
  const MAX_ANNOTATION_LENGTH = 295;

  function safeShapeName(raw, fallback = 'Shape') {
    const safeFallback =
      String(fallback ?? 'Shape')
        .replace(/[\r\n\t\0`]+/g, ' ')
        .replace(/\s+/g, ' ')
        .trim()
        .slice(0, MAX_NAME_LENGTH) || 'Shape';
    if (raw === null || raw === undefined) {
      return safeFallback;
    }
    const cleaned = String(raw)
      .replace(/[\r\n\t\0`]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, MAX_NAME_LENGTH);
    return cleaned.length > 0 ? cleaned : safeFallback;
  }

  function splitComponentSpec(fullName) {
    const parts = String(fullName ?? '')
      .split('/')
      .map((segment) => safeShapeName(segment, ''))
      .filter((segment) => segment.length > 0 && segment !== 'Shape');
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
    // Penpot components/v2가 board.name의 슬래시를 이미 path로 분리하므로 path와 name을 각각 고정한다.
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

  return {
    safeShapeName,
    splitComponentSpec,
    registerLibraryComponent,
    auditComponentPaths,
    resetSectionAndComponents,
    inspectBoardLayout,
  };
});
