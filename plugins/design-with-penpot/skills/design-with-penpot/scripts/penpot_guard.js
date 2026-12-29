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

  return {
    safeShapeName,
    splitComponentSpec,
    registerLibraryComponent,
    auditComponentPaths,
    resetSectionAndComponents,
    inspectBoardLayout,
  };
});
