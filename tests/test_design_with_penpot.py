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
        self.assertTrue((SKILL_DIR / "references/responsive-shells.md").is_file())
        self.assertTrue(GUARD_SCRIPT.is_file())

        for md_path in (
            PLUGIN_DIR / "README.md",
            SKILL_DIR / "SKILL.md",
            SKILL_DIR / "references/responsive-shells.md",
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


if __name__ == "__main__":
    unittest.main()
