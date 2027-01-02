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
  // 저작권 기호(©, ™)나 기하 삼각형(◀, ▶, ▾)은 제외하고 실제 컬러 이모지 아이콘만 잡는다.
  const LEADING_EMOJI_ICON_RE = /^(?:\p{Emoji_Presentation}|\p{Extended_Pictographic}\uFE0F)/u;
  const INTERACTIVE_CONTROL_NAME_RE =
    /(?:\b(?:button|btn|cta|icon[-_\s]?btn|icon[-_\s]?button|nav[-_\s]?item|tab|toggle|fab)\b|(?:버튼|탭))/i;
  const NON_TOUCH_CONTAINER_NAME_RE =
    /(?:\b(?:badge|pill|tag|chip|status|dot|divider|handle|indicator|caption|label|bar|list|group|section|wrapper|container|panel|tray|rail|sheet)\b|(?:배지|칩|태그|핸들|구분선|영역|목록|그룹|패널|바))/i;

  function parseHexColor(input) {
    if (input && typeof input === 'object' && Number.isFinite(input.r) && Number.isFinite(input.g) && Number.isFinite(input.b)) {
      const a = Number.isFinite(input.a) ? Math.min(1, Math.max(0, input.a)) : 1;
      return { r: input.r, g: input.g, b: input.b, a };
    }
    if (typeof input !== 'string') return null;
    const hex = input.trim().replace(/^#/, '');
    if (hex.length === 3) {
      const r = parseInt(hex[0] + hex[0], 16);
      const g = parseInt(hex[1] + hex[1], 16);
      const b = parseInt(hex[2] + hex[2], 16);
      if ([r, g, b].some(Number.isNaN)) return null;
      return { r, g, b, a: 1 };
    }
    if (hex.length === 6 || hex.length === 8) {
      const r = parseInt(hex.slice(0, 2), 16);
      const g = parseInt(hex.slice(2, 4), 16);
      const b = parseInt(hex.slice(4, 6), 16);
      const a = hex.length === 8 ? parseInt(hex.slice(6, 8), 16) / 255 : 1;
      if ([r, g, b, a].some(Number.isNaN)) return null;
      return { r, g, b, a };
    }
    return null;
  }

  function rgbToHex(color) {
    const toByte = (v) =>
      Math.min(255, Math.max(0, Math.round(v)))
        .toString(16)
        .padStart(2, '0');
    return `#${toByte(color.r)}${toByte(color.g)}${toByte(color.b)}`;
  }

  function compositeOver(fg, bg) {
    const alpha = fg.a + bg.a * (1 - fg.a);
    if (alpha <= 0) {
      return { r: 0, g: 0, b: 0, a: 0 };
    }
    return {
      r: (fg.r * fg.a + bg.r * bg.a * (1 - fg.a)) / alpha,
      g: (fg.g * fg.a + bg.g * bg.a * (1 - fg.a)) / alpha,
      b: (fg.b * fg.a + bg.b * bg.a * (1 - fg.a)) / alpha,
      a: alpha,
    };
  }

  function relativeLuminance(color) {
    const toLinear = (channel) => {
      const s = Math.min(1, Math.max(0, channel / 255));
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * toLinear(color.r) + 0.7152 * toLinear(color.g) + 0.0722 * toLinear(color.b);
  }

  function computeContrastRatio(fgInput, bgInput) {
    const fg = parseHexColor(fgInput);
    const bg = parseHexColor(bgInput);
    // 8자리 HEX 반올림 오차(254/255 ≈ 0.996)는 허용하되 반투명 배경은 대비 계산에서 제외한다.
    if (!fg || !bg || bg.a < 0.99) return null;
    const effectiveFg = fg.a < 0.999 ? compositeOver(fg, bg) : fg;
    const l1 = relativeLuminance(effectiveFg);
    const l2 = relativeLuminance(bg);
    const lighter = Math.max(l1, l2);
    const darker = Math.min(l1, l2);
    return (lighter + 0.05) / (darker + 0.05);
  }

  function extractSolidFill(shape) {
    const fills = Array.isArray(shape?.fills) ? shape.fills : [];
    const shapeOpacity = Number.isFinite(shape?.opacity) ? Math.min(1, Math.max(0, shape.opacity)) : 1;
    if (shapeOpacity <= 0 || fills.length === 0) {
      return { kind: 'none' };
    }
    let acc = null;
    for (const fill of fills) {
      if (!fill || fill.visible === false) continue;
      const fillOpacity = Number.isFinite(fill.fillOpacity) ? fill.fillOpacity : 1;
      const effectiveAlpha = Math.min(1, Math.max(0, fillOpacity * shapeOpacity));
      if (effectiveAlpha <= 0) continue;
      if (fill.fillColorGradient || fill.fillImage) {
        // 그라디언트·이미지 배경은 텍스트 위치별 실제 색을 정적으로 계산할 수 없어 오탐을 막기 위해 건너뛴다.
        return { kind: 'complex' };
      }
      const parsed = parseHexColor(fill.fillColor);
      if (!parsed) continue;
      const layer = { r: parsed.r, g: parsed.g, b: parsed.b, a: parsed.a * effectiveAlpha };
      acc = acc ? compositeOver(layer, acc) : layer;
    }
    return acc ? { kind: 'solid', color: acc } : { kind: 'none' };
  }

  function mergeBackground(baseBg, layerFill) {
    if (layerFill.kind === 'none') return baseBg;
    if (layerFill.kind === 'complex') return { kind: 'complex' };
    if (layerFill.color.a >= 0.999) {
      return { kind: 'solid', color: layerFill.color };
    }
    if (baseBg.kind === 'solid') {
      return { kind: 'solid', color: compositeOver(layerFill.color, baseBg.color) };
    }
    return { kind: 'unknown' };
  }

  function parseNumericPx(value) {
    if (Number.isFinite(value)) return value;
    if (typeof value === 'string') {
      const parsed = parseFloat(value);
      return Number.isFinite(parsed) ? parsed : NaN;
    }
    return NaN;
  }

  function parseFontWeight(value) {
    if (Number.isFinite(value)) return value;
    if (typeof value === 'string') {
      const normalized = value.trim().toLowerCase();
      if (normalized === 'bold' || normalized === 'extrabold' || normalized === 'black') return 700;
      if (normalized === 'semibold' || normalized === 'demibold') return 600;
      if (normalized === 'medium') return 500;
      if (normalized === 'normal' || normalized === 'regular') return 400;
      const parsed = parseInt(normalized, 10);
      return Number.isFinite(parsed) ? parsed : 400;
    }
    return 400;
  }

  function enclosesShape(outer, inner, tolerancePx = 2) {
    const ox = Number(outer.parentX) || 0;
    const oy = Number(outer.parentY) || 0;
    const ow = Number(outer.width) || 0;
    const oh = Number(outer.height) || 0;
    const ix = Number(inner.parentX) || 0;
    const iy = Number(inner.parentY) || 0;
    const iw = Number(inner.width) || 0;
    const ih = Number(inner.height) || 0;
    if (ow <= 0 || oh <= 0 || iw <= 0 || ih <= 0) return false;
    return (
      ox <= ix + tolerancePx &&
      oy <= iy + tolerancePx &&
      ox + ow >= ix + iw - tolerancePx &&
      oy + oh >= iy + ih - tolerancePx
    );
  }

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

  function rgbToHsl(color) {
    const r = Math.min(1, Math.max(0, color.r / 255));
    const g = Math.min(1, Math.max(0, color.g / 255));
    const b = Math.min(1, Math.max(0, color.b / 255));
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const l = (max + min) / 2;
    const d = max - min;
    const s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
    return { s, l };
  }

  function colorChroma(color) {
    return Math.max(color.r, color.g, color.b) - Math.min(color.r, color.g, color.b);
  }

  function colorDistance(a, b) {
    return Math.max(Math.abs(a.r - b.r), Math.abs(a.g - b.g), Math.abs(a.b - b.b));
  }

  function hasVisibleStroke(shape) {
    const strokes = Array.isArray(shape?.strokes) ? shape.strokes : [];
    return strokes.some(
      (st) =>
        st &&
        st.visible !== false &&
        (st.strokeOpacity === undefined || st.strokeOpacity > 0) &&
        (st.strokeWidth === undefined || st.strokeWidth > 0),
    );
  }

  function hasVisibleShadow(shape) {
    const shadows = Array.isArray(shape?.shadows) ? shape.shadows : [];
    return shadows.some((sh) => sh && sh.hidden !== true && sh.visible !== false);
  }

  function isFramedCardContainer(shape, rootBoard, inheritedBg, shapeFill) {
    if (!shape || shape.type !== 'board' || shape.id === rootBoard?.id) return false;
    const w = Number(shape.width) || 0;
    const h = Number(shape.height) || 0;
    if (w < 80 || h < 48) return false;
    const rootW = Number(rootBoard?.width) || 0;
    const rootH = Number(rootBoard?.height) || 0;
    // 전체 캔버스·사이드바·히어로 밴드 같은 큰 레이아웃 구역은 카드 중첩 깊이에서 제외한다.
    if (rootH > 0 && h >= rootH * 0.85) return false;
    if (rootW > 0 && rootH > 0 && w >= rootW * 0.8 && h >= rootH * 0.5) return false;
    const radius = getEffectiveRadius(shape);
    if (isPillOrCircle(shape, radius)) return false;
    const shapeName = String(shape.name ?? '').trim();
    if (INTERACTIVE_CONTROL_NAME_RE.test(shapeName)) return false;
    if (hasVisibleStroke(shape) || hasVisibleShadow(shape)) return true;
    if (shapeFill.kind === 'solid' && shapeFill.color.a >= 0.05) {
      if (inheritedBg.kind !== 'solid') return true;
      // #FFFFFF 위 #F8F9FA(차이 7)나 #F8F6F0 위 #FDFCF9(차이 9) 같은 옅은 트레이 표면도 단계로 센다.
      return colorDistance(shapeFill.color, inheritedBg.color) >= 5;
    }
    return false;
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
    const minNormalTextContrast = Number.isFinite(options.minNormalTextContrast)
      ? options.minNormalTextContrast
      : 4.5;
    const minLargeTextContrast = Number.isFinite(options.minLargeTextContrast)
      ? options.minLargeTextContrast
      : 3.0;
    const minFontSizePx = Number.isFinite(options.minFontSizePx)
      ? options.minFontSizePx
      : 11;
    const minTouchTargetPx = Number.isFinite(options.minTouchTargetPx)
      ? options.minTouchTargetPx
      : 44;
    const maxCardNestingDepth = Number.isFinite(options.maxCardNestingDepth)
      ? options.maxCardNestingDepth
      : 2;
    const minTintedBgChroma = Number.isFinite(options.minTintedBgChroma)
      ? options.minTintedBgChroma
      : 18;
    const minTintedBgSaturation = Number.isFinite(options.minTintedBgSaturation)
      ? options.minTintedBgSaturation
      : 0.25;

    const nestedRadiusPinch = [];
    const nearMissKeylines = [];
    const irregularStackGaps = [];
    const aiCopySmells = [];
    const lowTextContrast = [];
    const tinyText = [];
    const smallTouchTargets = [];
    const excessiveCardNesting = [];
    const grayTextOnTintedBg = [];

    function walk(container, inheritedBg, cardDepth, cardAncestors) {
      if (!isVisibleShape(container)) return;
      const containerFill = extractSolidFill(container);
      const currentBg = mergeBackground(inheritedBg, containerFill);
      let nextCardDepth = cardDepth;
      let nextCardAncestors = cardAncestors;
      if (
        maxCardNestingDepth > 0 &&
        isFramedCardContainer(container, rootBoard, inheritedBg, containerFill)
      ) {
        nextCardDepth = cardDepth + 1;
        nextCardAncestors = [...cardAncestors, String(container.name ?? container.id ?? 'Card')];
        if (nextCardDepth > maxCardNestingDepth) {
          excessiveCardNesting.push({
            id: container.id ?? null,
            name: String(container.name ?? ''),
            depth: nextCardDepth,
            maxCardNestingDepth,
            ancestorChain: nextCardAncestors,
          });
        }
      }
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

      // 3. AI 생성 시안 상투 문구·이모지 아이콘·명도 대비·최소 폰트·터치 타깃 검사
      const allCapsTexts = [];
      for (let idx = 0; idx < children.length; idx += 1) {
        const child = children[idx];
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
          if (raw.length > 0 && raw.length <= 48 && LEADING_EMOJI_ICON_RE.test(raw)) {
            aiCopySmells.push({ id: child.id ?? null, text: raw.slice(0, 48), kind: 'emoji-as-icon' });
          }
          if (STANDALONE_ALL_CAPS_RE.test(raw)) {
            allCapsTexts.push(raw);
          }

          const fontSize = parseNumericPx(child.fontSize);
          if (raw.length > 0 && Number.isFinite(fontSize) && fontSize > 0 && fontSize < minFontSizePx) {
            tinyText.push({
              id: child.id ?? null,
              text: raw.slice(0, 48),
              fontSize: Math.round(fontSize * 10) / 10,
              minFontSizePx,
            });
          }

          if (raw.length > 0) {
            let textBg = currentBg;
            for (let prevIdx = 0; prevIdx < idx; prevIdx += 1) {
              const prev = children[prevIdx];
              if (prev.type !== 'rectangle' && prev.type !== 'board') continue;
              if (!enclosesShape(prev, child)) continue;
              textBg = mergeBackground(textBg, extractSolidFill(prev));
            }
            const fgFill = extractSolidFill(child);
            if (textBg.kind === 'solid' && textBg.color.a >= 0.99 && fgFill.kind === 'solid') {
              const effectiveFg = fgFill.color.a < 0.999
                ? compositeOver(fgFill.color, textBg.color)
                : fgFill.color;
              const ratio = computeContrastRatio(effectiveFg, textBg.color);
              const weight = parseFontWeight(child.fontWeight);
              const isLargeText =
                Number.isFinite(fontSize) &&
                (fontSize >= 24 || (fontSize >= 18.66 && weight >= 700));
              const requiredRatio = isLargeText ? minLargeTextContrast : minNormalTextContrast;
              // 부동소수점 반올림 오차로 경계값이 오탐되지 않도록 0.01 여유를 둔다.
              if (ratio !== null && ratio < requiredRatio - 0.01) {
                lowTextContrast.push({
                  id: child.id ?? null,
                  text: raw.slice(0, 48),
                  parentName: container.name ?? '',
                  foreground: rgbToHex(effectiveFg),
                  background: rgbToHex(textBg.color),
                  contrastRatio: Math.round(ratio * 100) / 100,
                  requiredRatio,
                  fontSize: Number.isFinite(fontSize) ? fontSize : null,
                });
              }

              // WCAG 명도 대비를 통과해도 유색 배경 위 채도 낮은 회색 글자는 탁해지므로 별도로 검출한다.
              const bgHsl = rgbToHsl(textBg.color);
              const fgHsl = rgbToHsl(effectiveFg);
              if (
                colorChroma(textBg.color) >= minTintedBgChroma &&
                bgHsl.s >= minTintedBgSaturation &&
                fgHsl.s <= 0.18 &&
                fgHsl.l >= 0.25 &&
                fgHsl.l <= 0.78
              ) {
                grayTextOnTintedBg.push({
                  id: child.id ?? null,
                  text: raw.slice(0, 48),
                  parentName: container.name ?? '',
                  foreground: rgbToHex(effectiveFg),
                  background: rgbToHex(textBg.color),
                });
              }
            }
          }
        } else if (
          minTouchTargetPx > 0 &&
          (child.type === 'board' || child.type === 'rectangle')
        ) {
          const shapeName = String(child.name ?? '').trim();
          const w = Number(child.width) || 0;
          const h = Number(child.height) || 0;
          if (
            w > 0 &&
            h > 0 &&
            INTERACTIVE_CONTROL_NAME_RE.test(shapeName) &&
            !NON_TOUCH_CONTAINER_NAME_RE.test(shapeName) &&
            (w < minTouchTargetPx || h < minTouchTargetPx)
          ) {
            smallTouchTargets.push({
              id: child.id ?? null,
              name: shapeName,
              parentName: container.name ?? '',
              width: Math.round(w),
              height: Math.round(h),
              minTouchTargetPx,
            });
          }
        }

        if (child.children && child.children.length > 0) {
          walk(child, currentBg, nextCardDepth, nextCardAncestors);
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
      walk(rootBoard, { kind: 'unknown' }, 0, []);
    }

    return {
      ok:
        nestedRadiusPinch.length === 0 &&
        nearMissKeylines.length === 0 &&
        irregularStackGaps.length === 0 &&
        aiCopySmells.length === 0 &&
        lowTextContrast.length === 0 &&
        tinyText.length === 0 &&
        smallTouchTargets.length === 0 &&
        excessiveCardNesting.length === 0 &&
        grayTextOnTintedBg.length === 0,
      nestedRadiusPinch,
      nearMissKeylines,
      irregularStackGaps,
      aiCopySmells,
      lowTextContrast,
      tinyText,
      smallTouchTargets,
      excessiveCardNesting,
      grayTextOnTintedBg,
    };
  }

  return {
    safeShapeName,
    splitComponentSpec,
    registerLibraryComponent,
    auditComponentPaths,
    resetSectionAndComponents,
    inspectBoardLayout,
    computeContrastRatio,
    auditVisualCraft,
  };
});
