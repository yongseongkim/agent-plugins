import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "plugins/design-with-penpot"
SKILL_DIR = PLUGIN_DIR / "skills/design-with-penpot"
GUARD_SCRIPT = SKILL_DIR / "scripts/penpot_guard.js"
VERIFY_ASCII = ROOT / "plugins/ascii-system-diagram/skills/ascii-system-components/scripts/verify_ascii.py"


def run_node_json(js_body: str) -> dict:
    runner = f"""
const guard = require({json.dumps(str(GUARD_SCRIPT))});
const result = (() => {{
{js_body}
}})();
process.stdout.write(JSON.stringify(result));
"""
    proc = subprocess.run(
        ["node", "-e", runner],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        raise AssertionError(f"node exited with {proc.returncode}:\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout)


class DesignWithPenpotTests(unittest.TestCase):
    def test_plugin_bundle_files_and_ascii_diagrams_are_valid(self):
        self.assertTrue((PLUGIN_DIR / "plugin.json").is_file())
        self.assertTrue((PLUGIN_DIR / ".claude-plugin/plugin.json").is_file())
        self.assertTrue((PLUGIN_DIR / "README.md").is_file())
        self.assertTrue((SKILL_DIR / "SKILL.md").is_file())
        self.assertTrue((SKILL_DIR / "references/design-profiles.md").is_file())
        self.assertTrue((SKILL_DIR / "references/responsive-shells.md").is_file())
        self.assertTrue((SKILL_DIR / "references/visual-craft.md").is_file())
        self.assertTrue(GUARD_SCRIPT.is_file())

        for md_path in (
            PLUGIN_DIR / "README.md",
            SKILL_DIR / "SKILL.md",
            SKILL_DIR / "references/design-profiles.md",
            SKILL_DIR / "references/responsive-shells.md",
            SKILL_DIR / "references/visual-craft.md",
        ):
            res = subprocess.run(
                [sys.executable, str(VERIFY_ASCII), "--strict", str(md_path)],
                capture_output=True,
                text=True,
                cwd=str(ROOT),
            )
            self.assertEqual(res.returncode, 0, msg=f"{md_path}:\n{res.stdout}\n{res.stderr}")

    def test_safe_shape_name_strips_control_chars_and_bounds_length(self):
        data = run_node_json(
            """
            return {
              multiline: guard.safeShapeName("• Mobile: bottom-full\\n• Fold: bottom-left\\t`code`"),
              blank: guard.safeShapeName(" \\n\\t ", "FallbackText"),
              nullish: guard.safeShapeName(null),
              longName: guard.safeShapeName("A".repeat(95)),
              korean: guard.safeShapeName("01 / Shared UI Components · 320px Base"),
            };
            """
        )
        self.assertEqual(data["multiline"], "• Mobile: bottom-full • Fold: bottom-left code")
        self.assertNotIn("\n", data["multiline"])
        self.assertNotIn("`", data["multiline"])
        self.assertEqual(data["blank"], "FallbackText")
        self.assertEqual(data["nullish"], "Shape")
        self.assertEqual(len(data["longName"]), 60)
        self.assertEqual(data["korean"], "01 / Shared UI Components · 320px Base")

    def test_register_library_component_prevents_duplicate_category_path_and_caps_annotation(self):
        data = run_node_json(
            """
            const created = [];
            const penpot = {
              library: {
                local: {
                  components: created,
                  createComponent([board]) {
                    // Simulate Penpot components/v2 pre-splitting board.name on " / "
                    const parts = board.name.split("/").map(s => s.trim()).filter(Boolean);
                    const comp = {
                      id: "comp-" + (created.length + 1),
                      path: parts.length > 1 ? parts.slice(0, -1).join(" / ") : "",
                      name: parts.length > 1 ? parts[parts.length - 1] : board.name,
                      annotation: null,
                    };
                    created.push(comp);
                    return comp;
                  },
                },
              },
            };
            const b1 = { name: "Raw" };
            const c1 = guard.registerLibraryComponent(
              penpot,
              b1,
              "Chrome / Fold Search Pill (320px)",
              "X".repeat(340),
            );
            const b2 = { name: "Raw2" };
            const c2 = guard.registerLibraryComponent(
              penpot,
              b2,
              "Chrome /   / Mobile / Adaptive Top Bar",
              "",
            );
            const b3 = { name: "Raw3" };
            const c3 = guard.registerLibraryComponent(
              penpot,
              b3,
              "Icons / Shape",
              null,
            );
            return {
              c1: { path: c1.path, name: c1.name, annotationLen: c1.annotation.length },
              c2: { path: c2.path, name: c2.name, annotation: c2.annotation },
              c3: { path: c3.path, name: c3.name },
              auditClean: guard.auditComponentPaths(created),
              auditBroken: guard.auditComponentPaths([
                { id: "bad-1", path: "Chrome / Chrome", name: "Search Pill" },
                { id: "bad-2", path: "", name: "Sheet / Peek Bar" },
              ]),
            };
            """
        )
        self.assertEqual(data["c1"]["path"], "Chrome")
        self.assertEqual(data["c1"]["name"], "Fold Search Pill (320px)")
        self.assertLessEqual(data["c1"]["annotationLen"], 295)
        self.assertEqual(data["c2"]["path"], "Chrome / Mobile")
        self.assertEqual(data["c2"]["name"], "Adaptive Top Bar")
        self.assertIsNone(data["c2"]["annotation"])
        self.assertEqual(data["c3"], {"path": "Icons", "name": "Shape"})
        self.assertEqual(data["auditClean"], [])
        self.assertEqual(len(data["auditBroken"]), 2)

    def test_reset_section_and_components_converges_idempotently(self):
        data = run_node_json(
            """
            function makeEnv() {
              const boards = [
                { name: "01 / Shared UI Components", removed: false, remove() { this.removed = true; boards.splice(boards.indexOf(this), 1); } },
                { name: "02 / 3-Layout Shell Reference", removed: false, remove() { this.removed = true; boards.splice(boards.indexOf(this), 1); } },
                { name: "Keep / Flow Board", removed: false, remove() { this.removed = true; boards.splice(boards.indexOf(this), 1); } },
              ];
              const comps = [
                { path: "Chrome", name: "Search Pill", remove() { comps.splice(comps.indexOf(this), 1); } },
                { path: "Sheet", name: "Peek Bar", remove() { comps.splice(comps.indexOf(this), 1); } },
                { path: "Legacy", name: "Keep Me", remove() { comps.splice(comps.indexOf(this), 1); } },
              ];
              const page = { root: { children: boards } };
              const penpot = { library: { local: { components: comps } } };
              const opts = {
                sectionPrefixes: ["01 /", "02 /"],
                componentPaths: ["Chrome", "Sheet", "Card", "Panel", "Modal"],
              };
              const first = guard.resetSectionAndComponents(penpot, page, opts);
              const second = guard.resetSectionAndComponents(penpot, page, opts);
              return {
                first,
                second,
                remainingBoards: page.root.children.map(b => b.name),
                remainingComps: penpot.library.local.components.map(c => c.path + "/" + c.name),
              };
            }
            return makeEnv();
            """
        )
        self.assertEqual(data["first"], {"removedBoards": 2, "removedComponents": 2})
        self.assertEqual(data["second"], {"removedBoards": 0, "removedComponents": 0})
        self.assertEqual(data["remainingBoards"], ["Keep / Flow Board"])
        self.assertEqual(data["remainingComps"], ["Legacy/Keep Me"])

    def test_inspect_board_layout_catches_clipped_text_and_sibling_text_overlap(self):
        data = run_node_json(
            """
            function mkBoard(props) {
              const node = {
                id: props.id,
                name: props.name,
                type: "board",
                parentX: props.px || 0,
                parentY: props.py || 0,
                width: props.w,
                height: props.h,
                clipContent: props.clipContent !== undefined ? props.clipContent : true,
                children: [],
              };
              for (const ch of props.children || []) {
                ch.parent = node;
                node.children.push(ch);
              }
              return node;
            }
            function mkText(props) {
              return {
                id: props.id,
                name: props.name || props.chars,
                type: "text",
                characters: props.chars,
                parentX: props.px,
                parentY: props.py,
                width: props.w,
                height: props.h || 15,
                visible: props.visible !== undefined ? props.visible : true,
                hidden: Boolean(props.hidden),
              };
            }

            const broken = mkBoard({
              id: "root",
              name: "02 / Shell Reference",
              w: 2544,
              h: 1056,
              children: [
                mkBoard({
                  id: "pill-narrow",
                  name: "Badge Pill",
                  px: 24,
                  py: 20,
                  w: 220,
                  h: 24,
                  clipContent: true,
                  children: [
                    mkText({ id: "t-clip", chars: "Responsive Width Adaptation · 폭 확장 규칙", px: 12, py: 5, w: 218, h: 14 }),
                  ],
                }),
                mkText({ id: "cap-1", chars: "전체 폭 시트 · 긴 캡션", px: 48, py: 844, w: 475, h: 15 }),
                mkText({ id: "cap-2", chars: "좌측 320px 도킹 PeekSheet", px: 508, py: 844, w: 410, h: 15 }),
              ],
            });

            const fixed = mkBoard({
              id: "root-ok",
              name: "02 / Shell Reference Fixed",
              w: 2544,
              h: 1056,
              children: [
                mkBoard({
                  id: "pill-wide",
                  name: "Badge Pill",
                  px: 24,
                  py: 20,
                  w: 252,
                  h: 24,
                  clipContent: true,
                  children: [
                    mkText({ id: "t-ok", chars: "Responsive Width Adaptation · 폭 확장 규칙", px: 12, py: 5, w: 218, h: 14 }),
                  ],
                }),
                mkText({ id: "cap-1-ok", chars: "전체 폭 시트 · 짧은 캡션", px: 48, py: 844, w: 323, h: 15 }),
                mkText({ id: "cap-2-ok", chars: "좌측 320px 도킹 PeekSheet", px: 508, py: 844, w: 410, h: 15 }),
                mkText({ id: "cap-hidden", chars: "숨긴 텍스트", px: 508, py: 844, w: 410, h: 15, hidden: true }),
              ],
            });

            return {
              brokenReport: guard.inspectBoardLayout(broken),
              fixedReport: guard.inspectBoardLayout(fixed),
            };
            """
        )
        self.assertFalse(data["brokenReport"]["ok"])
        self.assertEqual(len(data["brokenReport"]["textClipped"]), 1)
        self.assertEqual(data["brokenReport"]["textClipped"][0]["parentName"], "Badge Pill")
        self.assertEqual(len(data["brokenReport"]["siblingTextOverlaps"]), 1)
        self.assertEqual(
            data["brokenReport"]["siblingTextOverlaps"][0]["pair"],
            ["cap-1", "cap-2"],
        )

        self.assertTrue(data["fixedReport"]["ok"])
        self.assertEqual(data["fixedReport"]["textClipped"], [])
        self.assertEqual(data["fixedReport"]["siblingTextOverlaps"], [])

    def test_audit_visual_craft_flags_ai_slop_and_accepts_refined_board(self):
        data = run_node_json(
            """
            function mkBoard(props) {
              const node = {
                id: props.id,
                name: props.name,
                type: "board",
                parentX: props.px || 0,
                parentY: props.py || 0,
                width: props.w,
                height: props.h,
                borderRadius: props.r || 0,
                flex: props.flex || null,
                grid: props.grid || null,
                clipContent: props.clipContent !== undefined ? props.clipContent : true,
                children: [],
              };
              for (const ch of props.children || []) {
                ch.parent = node;
                node.children.push(ch);
              }
              return node;
            }
            function mkText(props) {
              return {
                id: props.id,
                name: props.name || props.chars,
                type: "text",
                characters: props.chars,
                parentX: props.px,
                parentY: props.py,
                width: props.w,
                height: props.h || 16,
                visible: props.visible !== undefined ? props.visible : true,
                hidden: Boolean(props.hidden),
              };
            }

            const sloppy = mkBoard({
              id: "dash-slop",
              name: "Vibecoded FinTrack",
              w: 1200,
              h: 800,
              children: [
                mkBoard({
                  id: "sidebar-slop",
                  name: "Sidebar",
                  px: 0,
                  py: 0,
                  w: 240,
                  h: 800,
                  r: 16,
                  children: [
                    mkText({ id: "h1", chars: "TRANSACTIONS", px: 20, py: 180, w: 110 }),
                    mkText({ id: "h2", chars: "ACCOUNTS", px: 25, py: 420, w: 90 }),
                    mkText({ id: "h3", chars: "SAVINGS GOALS", px: 20, py: 610, w: 120 }),
                    mkBoard({ id: "nav-1", name: "Overview", px: 16, py: 64, w: 208, h: 36, r: 8 }),
                    mkBoard({ id: "nav-2", name: "Analytics", px: 16, py: 119, w: 208, h: 36, r: 8 }),
                    mkBoard({ id: "nav-3", name: "Recurring", px: 16, py: 208, w: 208, h: 36, r: 8 }),
                  ],
                }),
                mkBoard({
                  id: "main-slop",
                  name: "Main",
                  px: 240,
                  py: 0,
                  w: 960,
                  h: 800,
                  children: [
                    mkText({
                      id: "sub-em",
                      chars: "April 2026 — income, expenses, savings and goals",
                      px: 48,
                      py: 96,
                      w: 380,
                    }),
                    mkBoard({
                      id: "kanban-tray",
                      name: "Bills Column",
                      px: 48,
                      py: 360,
                      w: 260,
                      h: 240,
                      r: 12,
                      children: [
                        mkBoard({
                          id: "bill-card",
                          name: "Electric Bill Card",
                          px: 8,
                          py: 40,
                          w: 244,
                          h: 184,
                          r: 16,
                          children: [
                            mkText({ id: "txn-id", chars: "TXN-041", px: 16, py: 16, w: 68 }),
                          ],
                        }),
                      ],
                    }),
                  ],
                }),
              ],
            });

            const refined = mkBoard({
              id: "dash-clean",
              name: "Refined fintrack",
              w: 1200,
              h: 800,
              children: [
                mkBoard({
                  id: "sidebar-clean",
                  name: "Sidebar",
                  px: 0,
                  py: 0,
                  w: 240,
                  h: 800,
                  r: 16,
                  children: [
                    mkText({ id: "ch1", chars: "Transactions", px: 20, py: 180, w: 110 }),
                    mkText({ id: "sub1", chars: "Income", px: 44, py: 216, w: 80 }),
                    mkText({ id: "ch2", chars: "Accounts", px: 20, py: 420, w: 90 }),
                    mkBoard({ id: "cnav-1", name: "Dashboard", px: 12, py: 64, w: 216, h: 36, r: 8 }),
                    mkBoard({ id: "cnav-2", name: "Analytics", px: 12, py: 108, w: 216, h: 36, r: 8 }),
                    mkBoard({ id: "cnav-3", name: "Recurring", px: 12, py: 152, w: 216, h: 36, r: 8 }),
                  ],
                }),
                mkBoard({
                  id: "main-clean",
                  name: "Main",
                  px: 240,
                  py: 0,
                  w: 960,
                  h: 800,
                  children: [
                    mkText({
                      id: "sub-clean",
                      chars: "April 2026 income, expenses, savings and goals",
                      px: 48,
                      py: 96,
                      w: 360,
                    }),
                    mkBoard({
                      id: "kanban-clean",
                      name: "Bills Column",
                      px: 48,
                      py: 360,
                      w: 260,
                      h: 240,
                      r: 16,
                      children: [
                        mkBoard({
                          id: "rent-card",
                          name: "Rent Card",
                          px: 8,
                          py: 40,
                          w: 244,
                          h: 192,
                          r: 8,
                          children: [
                            mkText({ id: "eyebrow", chars: "HOUSING", px: 16, py: 16, w: 64 }),
                            mkBoard({ id: "paid-pill", name: "Paid Badge", px: 184, py: 12, w: 44, h: 22, r: 999 }),
                            mkText({ id: "rent-title", chars: "Rent of October", px: 16, py: 48, w: 140 }),
                          ],
                        }),
                      ],
                    }),
                  ],
                }),
              ],
            });

            return {
              sloppyReport: guard.auditVisualCraft(sloppy),
              refinedReport: guard.auditVisualCraft(refined),
            };
            """
        )
        sloppy = data["sloppyReport"]
        self.assertFalse(sloppy["ok"])
        self.assertEqual(len(sloppy["nestedRadiusPinch"]), 1)
        self.assertEqual(sloppy["nestedRadiusPinch"][0]["childName"], "Electric Bill Card")
        self.assertEqual(sloppy["nestedRadiusPinch"][0]["recommendedMaxRadius"], 4)
        self.assertGreaterEqual(len(sloppy["nearMissKeylines"]), 1)
        self.assertGreaterEqual(len(sloppy["irregularStackGaps"]), 1)
        smell_kinds = {item["kind"] for item in sloppy["aiCopySmells"]}
        self.assertIn("synthetic-id", smell_kinds)
        self.assertIn("em-dash-boilerplate", smell_kinds)
        self.assertIn("overused-all-caps-headers", smell_kinds)

        refined = data["refinedReport"]
        self.assertTrue(refined["ok"], msg=json.dumps(refined, ensure_ascii=False, indent=2))
        self.assertEqual(refined["nestedRadiusPinch"], [])
        self.assertEqual(refined["nearMissKeylines"], [])
        self.assertEqual(refined["irregularStackGaps"], [])
        self.assertEqual(refined["aiCopySmells"], [])
        self.assertEqual(refined["lowTextContrast"], [])
        self.assertEqual(refined["tinyText"], [])
        self.assertEqual(refined["smallTouchTargets"], [])

    def test_contrast_ratio_and_accessibility_guard_rules(self):
        data = run_node_json(
            """
            const ratios = {
              blackOnWhite: guard.computeContrastRatio("#000000", "#ffffff"),
              sunreiInk: guard.computeContrastRatio("#2f2b27", "#f8f6f0"),
              sunreiMuted: guard.computeContrastRatio("#6e6860", "#f8f6f0"),
              sunreiHint: guard.computeContrastRatio("#a39e95", "#f8f6f0"),
              robinInk: guard.computeContrastRatio("#141414", "#ffffff"),
              robinSoft: guard.computeContrastRatio("#52565c", "#ffffff"),
              robinFaint: guard.computeContrastRatio("#666b73", "#ffffff"),
              robinDarkText: guard.computeContrastRatio("#f4f5f7", "#121417"),
              robinDarkMuted: guard.computeContrastRatio("#a8b0bc", "#121417"),
              robinInkOnLime: guard.computeContrastRatio("#141414", "#e2ff3a"),
            };

            const brokenA11y = {
              id: "root-a11y-bad",
              name: "Broken A11y Board",
              type: "board",
              width: 390,
              height: 844,
              fills: [{ fillColor: "#f8f6f0", fillOpacity: 1 }],
              children: [
                {
                  id: "t-low",
                  type: "text",
                  characters: "보조 안내 문구",
                  parentX: 16,
                  parentY: 20,
                  width: 180,
                  height: 18,
                  fontSize: 13,
                  fontWeight: 400,
                  fills: [{ fillColor: "#a39e95", fillOpacity: 1 }],
                },
                {
                  id: "t-tiny",
                  type: "text",
                  characters: "9px 미세 각주",
                  parentX: 16,
                  parentY: 52,
                  width: 120,
                  height: 12,
                  fontSize: 9,
                  fontWeight: 400,
                  fills: [{ fillColor: "#2f2b27", fillOpacity: 1 }],
                },
                {
                  id: "t-emoji-lead",
                  type: "text",
                  characters: "🚀 빠른 탐색",
                  parentX: 16,
                  parentY: 80,
                  width: 120,
                  height: 18,
                  fontSize: 14,
                  fills: [{ fillColor: "#2f2b27", fillOpacity: 1 }],
                },
                {
                  id: "t-emoji-solo",
                  type: "text",
                  characters: "⚙️",
                  parentX: 16,
                  parentY: 112,
                  width: 20,
                  height: 20,
                  fontSize: 16,
                  fills: [{ fillColor: "#2f2b27", fillOpacity: 1 }],
                },
                {
                  id: "btn-small",
                  name: "Close Button",
                  type: "board",
                  parentX: 330,
                  parentY: 16,
                  width: 32,
                  height: 32,
                  fills: [{ fillColor: "#eceae1", fillOpacity: 1 }],
                  children: [],
                },
                {
                  id: "btn-ko-small",
                  name: "로그인 버튼",
                  type: "board",
                  parentX: 16,
                  parentY: 150,
                  width: 96,
                  height: 34,
                  fills: [{ fillColor: "#6495ed", fillOpacity: 1 }],
                  children: [],
                },
                {
                  id: "rect-grad",
                  name: "Gradient Hero",
                  type: "rectangle",
                  parentX: 0,
                  parentY: 220,
                  width: 390,
                  height: 120,
                  fills: [{ fillColorGradient: { type: "linear" }, fillOpacity: 1 }],
                },
                {
                  id: "t-over-grad",
                  type: "text",
                  characters: "그라디언트 위 텍스트",
                  parentX: 16,
                  parentY: 240,
                  width: 160,
                  height: 20,
                  fontSize: 14,
                  fills: [{ fillColor: "#999999", fillOpacity: 1 }],
                },
              ],
            };

            const editorialClean = {
              id: "root-editorial",
              name: "P01 · 나랏일보고서 홈",
              type: "board",
              width: 1440,
              height: 900,
              fills: [{ fillColor: "#ffffff", fillOpacity: 1 }],
              children: [
                {
                  id: "hero-dark",
                  name: "Hero Briefing",
                  type: "board",
                  parentX: 0,
                  parentY: 0,
                  width: 1440,
                  height: 280,
                  borderRadius: 0,
                  fills: [{ fillColor: "#121417", fillOpacity: 1 }],
                  children: [
                    {
                      id: "lime-mark-bg",
                      name: "Lime Mark",
                      type: "rectangle",
                      parentX: 42,
                      parentY: 32,
                      width: 152,
                      height: 36,
                      fills: [{ fillColor: "#e2ff3a", fillOpacity: 1 }],
                    },
                    {
                      id: "lime-mark-text",
                      type: "text",
                      characters: "나랏일보고서",
                      parentX: 48,
                      parentY: 38,
                      width: 140,
                      height: 24,
                      fontSize: 20,
                      fontWeight: 600,
                      fills: [{ fillColor: "#141414", fillOpacity: 1 }],
                    },
                    {
                      id: "hero-title",
                      type: "text",
                      characters: "우리 동네 의원·의회 지출 한눈에 보기",
                      parentX: 48,
                      parentY: 96,
                      width: 560,
                      height: 48,
                      fontSize: 38,
                      fontWeight: 400,
                      fills: [{ fillColor: "#f4f5f7", fillOpacity: 1 }],
                    },
                    {
                      id: "hero-muted",
                      type: "text",
                      characters: "2023.01 – 2024.12 · 정치자금 기준",
                      parentX: 48,
                      parentY: 160,
                      width: 320,
                      height: 20,
                      fontSize: 12,
                      fills: [{ fillColor: "#a8b0bc", fillOpacity: 1 }],
                    },
                  ],
                },
                {
                  id: "eyebrow-11",
                  type: "text",
                  characters: "나랏일보고서 / 내 지역",
                  parentX: 48,
                  parentY: 312,
                  width: 180,
                  height: 16,
                  fontSize: 11,
                  fills: [{ fillColor: "#52565c", fillOpacity: 1 }],
                },
                {
                  id: "glyph-safe-1",
                  type: "text",
                  characters: "© 2026 나랏일보고서 · ↑ 8.2% · ◀ 이전",
                  parentX: 48,
                  parentY: 344,
                  width: 320,
                  height: 18,
                  fontSize: 12,
                  fills: [{ fillColor: "#666b73", fillOpacity: 1 }],
                },
                {
                  id: "tab-bar-container",
                  name: "Tab Bar",
                  type: "board",
                  parentX: 48,
                  parentY: 380,
                  width: 420,
                  height: 36,
                  fills: [{ fillColor: "#f1f2f4", fillOpacity: 1 }],
                  children: [],
                },
                {
                  id: "badge-pill",
                  name: "Funding Badge",
                  type: "board",
                  parentX: 48,
                  parentY: 432,
                  width: 72,
                  height: 24,
                  fills: [{ fillColor: "#eaf1f8", fillOpacity: 1 }],
                  children: [],
                },
                {
                  id: "action-btn-ok",
                  name: "검색 버튼",
                  type: "board",
                  parentX: 48,
                  parentY: 472,
                  width: 96,
                  height: 44,
                  fills: [{ fillColor: "#141414", fillOpacity: 1 }],
                  children: [],
                },
                {
                  id: "desktop-compact-tab",
                  name: "결산 Tab",
                  type: "board",
                  parentX: 160,
                  parentY: 472,
                  width: 76,
                  height: 38,
                  fills: [{ fillColor: "#ffffff", fillOpacity: 1 }],
                  children: [],
                },
              ],
            };

            return {
              ratios,
              brokenReport: guard.auditVisualCraft(brokenA11y),
              editorialDefaultReport: guard.auditVisualCraft(editorialClean),
              editorialDesktopReport: guard.auditVisualCraft(editorialClean, { minTouchTargetPx: 36 }),
            };
            """
        )
        ratios = data["ratios"]
        self.assertAlmostEqual(ratios["blackOnWhite"], 21.0, places=2)
        self.assertAlmostEqual(ratios["sunreiInk"], 12.99, places=2)
        self.assertAlmostEqual(ratios["sunreiMuted"], 5.10, places=2)
        self.assertAlmostEqual(ratios["sunreiHint"], 2.47, places=2)
        self.assertAlmostEqual(ratios["robinInk"], 18.42, places=2)
        self.assertAlmostEqual(ratios["robinSoft"], 7.38, places=2)
        self.assertAlmostEqual(ratios["robinFaint"], 5.36, places=2)
        self.assertAlmostEqual(ratios["robinDarkText"], 16.91, places=2)
        self.assertAlmostEqual(ratios["robinDarkMuted"], 8.44, places=2)
        self.assertAlmostEqual(ratios["robinInkOnLime"], 16.32, places=2)

        broken = data["brokenReport"]
        self.assertFalse(broken["ok"])
        self.assertEqual(len(broken["lowTextContrast"]), 1)
        self.assertEqual(broken["lowTextContrast"][0]["id"], "t-low")
        self.assertEqual(len(broken["tinyText"]), 1)
        self.assertEqual(broken["tinyText"][0]["id"], "t-tiny")
        emoji_ids = [item["id"] for item in broken["aiCopySmells"] if item["kind"] == "emoji-as-icon"]
        self.assertEqual(emoji_ids, ["t-emoji-lead", "t-emoji-solo"])
        small_ids = [item["id"] for item in broken["smallTouchTargets"]]
        self.assertEqual(small_ids, ["btn-small", "btn-ko-small"])

        # Default 44px catches desktop compact 38px tab, while desktop override (36px) passes cleanly.
        self.assertEqual(
            [item["id"] for item in data["editorialDefaultReport"]["smallTouchTargets"]],
            ["desktop-compact-tab"],
        )
        desktop_ok = data["editorialDesktopReport"]
        self.assertTrue(desktop_ok["ok"], msg=json.dumps(desktop_ok, ensure_ascii=False, indent=2))
        self.assertEqual(desktop_ok["lowTextContrast"], [])
        self.assertEqual(desktop_ok["tinyText"], [])
        self.assertEqual(desktop_ok["aiCopySmells"], [])
        self.assertEqual(desktop_ok["smallTouchTargets"], [])
        self.assertEqual(desktop_ok["excessiveCardNesting"], [])
        self.assertEqual(desktop_ok["grayTextOnTintedBg"], [])

    def test_audit_visual_craft_catches_excessive_card_nesting_and_gray_on_tint(self):
        data = run_node_json(
            """
            const sloppyNestedAndTinted = {
              id: "root-bad",
              name: "Sloppy Cards & Tints",
              type: "board",
              width: 1200,
              height: 800,
              fills: [{ fillColor: "#ffffff", fillOpacity: 1 }],
              children: [
                {
                  id: "tray-1",
                  name: "Outer Tray",
                  type: "board",
                  parentX: 32,
                  parentY: 32,
                  width: 360,
                  height: 400,
                  borderRadius: 20,
                  fills: [{ fillColor: "#f8f9fa", fillOpacity: 1 }],
                  children: [
                    {
                      id: "card-2",
                      name: "Middle Card",
                      type: "board",
                      parentX: 12,
                      parentY: 12,
                      width: 336,
                      height: 360,
                      borderRadius: 12,
                      fills: [{ fillColor: "#ffffff", fillOpacity: 1 }],
                      strokes: [{ strokeColor: "#e2e4e7", strokeWidth: 1, strokeOpacity: 1 }],
                      children: [
                        {
                          id: "subcard-3",
                          name: "Inner Subcard",
                          type: "board",
                          parentX: 12,
                          parentY: 12,
                          width: 312,
                          height: 160,
                          borderRadius: 6,
                          fills: [{ fillColor: "#f1f2f4", fillOpacity: 1 }],
                          strokes: [{ strokeColor: "#d2d6dc", strokeWidth: 1, strokeOpacity: 1 }],
                          children: [
                            {
                              id: "subcard-text",
                              type: "text",
                              characters: "3중 중첩 카드 본문",
                              parentX: 12,
                              parentY: 12,
                              width: 160,
                              height: 18,
                              fontSize: 14,
                              fills: [{ fillColor: "#141414", fillOpacity: 1 }],
                            },
                          ],
                        },
                      ],
                    },
                  ],
                },
                {
                  id: "tinted-banner",
                  name: "Info Banner",
                  type: "board",
                  parentX: 432,
                  parentY: 32,
                  width: 360,
                  height: 96,
                  borderRadius: 12,
                  fills: [{ fillColor: "#dbeafe", fillOpacity: 1 }],
                  children: [
                    {
                      id: "gray-on-blue",
                      type: "text",
                      characters: "WCAG는 넘지만 파란 배경 위 회색 글자",
                      parentX: 16,
                      parentY: 16,
                      width: 280,
                      height: 20,
                      fontSize: 14,
                      fills: [{ fillColor: "#52565c", fillOpacity: 1 }],
                    },
                    {
                      id: "tinted-ink-ok",
                      type: "text",
                      characters: "같은 계열 진한 네이비 잉크",
                      parentX: 16,
                      parentY: 48,
                      width: 240,
                      height: 20,
                      fontSize: 14,
                      fills: [{ fillColor: "#1e4d7b", fillOpacity: 1 }],
                    },
                  ],
                },
              ],
            };

            const cleanDepthAndTints = {
              id: "root-good",
              name: "Clean Tray & Tints",
              type: "board",
              width: 1200,
              height: 800,
              fills: [{ fillColor: "#f8f6f0", fillOpacity: 1 }],
              children: [
                {
                  id: "sidebar-region",
                  name: "Sidebar",
                  type: "board",
                  parentX: 0,
                  parentY: 0,
                  width: 320,
                  height: 800,
                  fills: [{ fillColor: "#fdfcf9", fillOpacity: 1 }],
                  children: [
                    {
                      id: "tray-ok",
                      name: "Place List Tray",
                      type: "board",
                      parentX: 16,
                      parentY: 24,
                      width: 288,
                      height: 260,
                      borderRadius: 16,
                      fills: [{ fillColor: "#eceae1", fillOpacity: 1 }],
                      children: [
                        {
                          id: "card-ok",
                          name: "Place Card",
                          type: "board",
                          parentX: 8,
                          parentY: 8,
                          width: 272,
                          height: 120,
                          borderRadius: 8,
                          fills: [{ fillColor: "#fdfcf9", fillOpacity: 1 }],
                          children: [
                            {
                              id: "warm-muted-text",
                              type: "text",
                              characters: "웜 페이퍼 위 보조 잉크는 정상",
                              parentX: 12,
                              parentY: 12,
                              width: 220,
                              height: 18,
                              fontSize: 13,
                              fills: [{ fillColor: "#6e6860", fillOpacity: 1 }],
                            },
                          ],
                        },
                      ],
                    },
                  ],
                },
                {
                  id: "amber-callout",
                  name: "Amber Callout",
                  type: "board",
                  parentX: 360,
                  parentY: 24,
                  width: 360,
                  height: 80,
                  borderRadius: 8,
                  fills: [{ fillColor: "#fff4e5", fillOpacity: 1 }],
                  children: [
                    {
                      id: "amber-ink-text",
                      type: "text",
                      characters: "앰버 틴트 위 앰버 진한 잉크",
                      parentX: 16,
                      parentY: 20,
                      width: 240,
                      height: 18,
                      fontSize: 14,
                      fills: [{ fillColor: "#9a4e00", fillOpacity: 1 }],
                    },
                  ],
                },
              ],
            };

            return {
              bad: guard.auditVisualCraft(sloppyNestedAndTinted),
              good: guard.auditVisualCraft(cleanDepthAndTints),
              badDisabled: guard.auditVisualCraft(sloppyNestedAndTinted, { maxCardNestingDepth: 0 }),
            };
            """
        )
        bad = data["bad"]
        self.assertFalse(bad["ok"])
        self.assertEqual(len(bad["excessiveCardNesting"]), 1)
        self.assertEqual(bad["excessiveCardNesting"][0]["id"], "subcard-3")
        self.assertEqual(bad["excessiveCardNesting"][0]["depth"], 3)
        self.assertEqual(
            bad["excessiveCardNesting"][0]["ancestorChain"],
            ["Outer Tray", "Middle Card", "Inner Subcard"],
        )
        # #52565c on #dbeafe passes WCAG 4.5:1 (~5.98:1), yet grayTextOnTintedBg catches it cleanly.
        self.assertEqual(bad["lowTextContrast"], [])
        self.assertEqual(len(bad["grayTextOnTintedBg"]), 1)
        self.assertEqual(bad["grayTextOnTintedBg"][0]["id"], "gray-on-blue")

        self.assertEqual(data["badDisabled"]["excessiveCardNesting"], [])

        good = data["good"]
        self.assertTrue(good["ok"], msg=json.dumps(good, ensure_ascii=False, indent=2))
        self.assertEqual(good["excessiveCardNesting"], [])
        self.assertEqual(good["grayTextOnTintedBg"], [])


if __name__ == "__main__":
    unittest.main()
