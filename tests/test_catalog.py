import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None


ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class CatalogTests(unittest.TestCase):
    def test_both_catalogs_expose_every_plugin_and_its_bundled_skills(self):
        codex = read_json(ROOT / ".agents/plugins/marketplace.json")
        claude = read_json(ROOT / ".claude-plugin/marketplace.json")
        self.assertEqual(codex["name"], claude["name"])

        packages = {path.name: path for path in (ROOT / "plugins").iterdir() if path.is_dir()}
        for catalog in (codex, claude):
            self.assertCountEqual([entry["name"] for entry in catalog["plugins"]], packages.keys())
        for entry in codex["plugins"]:
            self.assertEqual(ROOT / entry["source"]["path"], packages[entry["name"]])
        for entry in claude["plugins"]:
            self.assertEqual(ROOT / entry["source"], packages[entry["name"]])

        for name, package in packages.items():
            with self.subTest(plugin=name):
                portable = read_json(package / "plugin.json")
                native = read_json(package / ".claude-plugin/plugin.json")
                self.assertEqual(portable["name"], name)
                for key in ("name", "version", "description", "author"):
                    self.assertEqual(portable[key], native[key])
                self.assertTrue(list((package / "skills").glob("*/SKILL.md")))

    @unittest.skipUnless(yaml, "install PyYAML for skill metadata validation")
    def test_skill_frontmatter_identifies_each_bundled_skill(self):
        for path in (ROOT / "plugins").glob("*/skills/*/SKILL.md"):
            with self.subTest(path=path):
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(lines[0], "---")
                metadata = yaml.safe_load("\n".join(lines[1:lines.index("---", 1)]))
                self.assertEqual(metadata["name"], path.parent.name)
                self.assertIsInstance(metadata["description"], str)
                self.assertTrue(metadata["description"].strip())

    def test_legacy_video_analysis_path_resolves_to_packaged_skill(self):
        legacy = ROOT / "skills/video-analysis"
        self.assertTrue(legacy.is_symlink())
        self.assertEqual(legacy.resolve(strict=True), ROOT / "plugins/video-analysis/skills/video-analysis")

    def test_korean_dev_prose_declares_antigravity_and_claude_hooks(self):
        package = ROOT / "plugins/korean-dev-prose"
        hook_script = package / "hooks/remind_prose_skill.py"
        self.assertTrue(hook_script.is_file())
        self.assertFalse((package / "hooks/hooks.json").exists())

        agy_hooks = read_json(package / "hooks.json")
        self.assertIn("remind-edit-korean-dev-prose", agy_hooks)
        spec = agy_hooks["remind-edit-korean-dev-prose"]
        self.assertEqual([entry["matcher"] for entry in spec["PreToolUse"]], ["write_file|edit_file"])
        self.assertEqual([entry["matcher"] for entry in spec["PostToolUse"]], ["read_file"])

        claude_manifest = read_json(package / ".claude-plugin/plugin.json")
        claude_hooks_rel = claude_manifest["hooks"]
        self.assertEqual(claude_hooks_rel, "./hooks/claude-hooks.json")
        claude_hooks = read_json(package / claude_hooks_rel)["hooks"]
        self.assertEqual([entry["matcher"] for entry in claude_hooks["SessionStart"]], ["clear|compact"])
        self.assertEqual([entry["matcher"] for entry in claude_hooks["PostToolUse"]], ["Edit|Write|MultiEdit"])

    def test_korean_dev_prose_vendored_ascii_diagram_assets_stay_in_sync_and_standalone(self):
        # 두 플러그인을 함께 설치할 때 스킬 이름 충돌이 생기지 않도록 korean-dev-prose는
        # 별도 ascii-system-components·ascii-user-flow 스킬을 복제하지 않고 내부 references/scripts로만 벤더링한다.
        self.assertFalse((ROOT / "plugins/korean-dev-prose/skills/ascii-system-components").exists())
        self.assertFalse((ROOT / "plugins/korean-dev-prose/skills/ascii-user-flow").exists())
        self.assertTrue((ROOT / "plugins/ascii-system-diagram/skills/ascii-system-components/SKILL.md").is_file())
        self.assertTrue((ROOT / "plugins/ascii-system-diagram/skills/ascii-user-flow/SKILL.md").is_file())

        sync_path = ROOT / "scripts/sync_vendored_assets.py"
        spec = importlib.util.spec_from_file_location("sync_vendored_assets", sync_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.sync_all(root=ROOT, check_only=True), [])

        # 단독 설치 환경을 모사하기 위해 korean-dev-prose 플러그인 폴더만 임시 경로로 복사해 실행한다.
        with tempfile.TemporaryDirectory() as tmpdir:
            isolated = Path(tmpdir) / "korean-dev-prose"
            shutil.copytree(ROOT / "plugins/korean-dev-prose", isolated)
            vendored_script = isolated / "skills/edit-korean-dev-prose/scripts/verify_ascii.py"
            vendored_guide = isolated / "skills/edit-korean-dev-prose/references/ascii-diagram-guide.md"
            self.assertTrue(vendored_script.is_file())
            self.assertTrue(vendored_guide.is_file())

            res = subprocess.run(
                [sys.executable, str(vendored_script), "--strict", str(vendored_guide)],
                capture_output=True,
                text=True,
                cwd=tmpdir,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + res.stderr)
