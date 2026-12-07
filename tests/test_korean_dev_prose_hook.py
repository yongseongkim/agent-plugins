import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins/korean-dev-prose"
HOOK_SCRIPT = PLUGIN_ROOT / "hooks/remind_prose_skill.py"
SKILL_PATH = (PLUGIN_ROOT / "skills/edit-korean-dev-prose/SKILL.md").resolve()


class KoreanDevProseHookTests(unittest.TestCase):
    def run_hook(self, payload, tmpdir):
        env = os.environ.copy()
        env["TMPDIR"] = tmpdir
        result = subprocess.run(
            [sys.executable, str(HOOK_SCRIPT)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            cwd=str(PLUGIN_ROOT),
            env=env,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        output = result.stdout.strip()
        return json.loads(output) if output else None

    def test_antigravity_denies_first_prose_edit_once_then_allows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = {
                "hookEventName": "PreToolUse",
                "conversationId": "conv-1",
                "cwd": tmpdir,
                "toolCall": {
                    "id": "call-1",
                    "name": "edit_file",
                    "args": {
                        "Path": "src/service.py",
                        "Target": "return value",
                        "Replacement": "# 만료 시각은 UTC로 저장한다.\nreturn value",
                    },
                },
            }

            first = self.run_hook(payload, tmpdir)
            self.assertEqual(first["decision"], "deny")
            self.assertIn(str(SKILL_PATH), first["reason"])

            second = self.run_hook(payload, tmpdir)
            self.assertEqual(second, {"decision": "allow"})

            other_conversation = dict(payload, conversationId="conv-2")
            third = self.run_hook(other_conversation, tmpdir)
            self.assertEqual(third["decision"], "deny")

    def test_antigravity_read_skill_suppresses_first_edit_denial(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            read_other = {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-read-other",
                "cwd": tmpdir,
                "toolCall": {
                    "id": "call-r1",
                    "name": "read_file",
                    "args": {"Path": "/tmp/README.md"},
                },
            }
            self.assertEqual(self.run_hook(read_other, tmpdir), {})

            write_md = {
                "hookEventName": "PreToolUse",
                "conversationId": "conv-read-other",
                "cwd": tmpdir,
                "toolCall": {
                    "id": "call-w1",
                    "name": "write_file",
                    "args": {"Path": "README.md", "Content": "# Guide\n"},
                },
            }
            self.assertEqual(self.run_hook(write_md, tmpdir)["decision"], "deny")

            read_skill = {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-read-skill",
                "cwd": tmpdir,
                "toolCall": {
                    "id": "call-r2",
                    "name": "read_file",
                    "args": {"Path": str(SKILL_PATH)},
                },
            }
            self.assertEqual(self.run_hook(read_skill, tmpdir), {})

            write_after_read = dict(write_md, conversationId="conv-read-skill")
            self.assertEqual(self.run_hook(write_after_read, tmpdir), {"decision": "allow"})

    def test_antigravity_filters_non_prose_urls_unchanged_comments_and_artifacts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            artifact_dir = os.path.join(tmpdir, "artifacts")
            base = {
                "hookEventName": "PreToolUse",
                "conversationId": "conv-filter",
                "cwd": tmpdir,
                "artifactDirectoryPath": artifact_dir,
            }

            ignored_cases = [
                {
                    "name": "edit_file",
                    "args": {
                        "Path": "app.ts",
                        "Target": "const url = 'http://old.example';",
                        "Replacement": "const url = 'https://new.example/path';",
                    },
                },
                {
                    "name": "edit_file",
                    "args": {
                        "Path": "app.kt",
                        "Target": "// 기존 주석\nval count = 1",
                        "Replacement": "// 기존 주석\nval count = 2",
                    },
                },
                {
                    "name": "write_file",
                    "args": {
                        "Path": os.path.join(artifact_dir, "plan.md"),
                        "Content": "# 작업 계획\n",
                    },
                },
            ]
            for idx, tool_call in enumerate(ignored_cases):
                with self.subTest(case=idx):
                    response = self.run_hook({**base, "toolCall": tool_call}, tmpdir)
                    self.assertEqual(response, {"decision": "allow"})

            # Ignored edits must not consume the conversation reminder marker.
            multi_edit_korean = {
                **base,
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": "app.kt",
                        "Edits": [
                            {"Target": "val a = 1", "Replacement": "val a = 2"},
                            {"Target": 'throw Error("bad")', "Replacement": 'throw Error("잘못된 요청")'},
                        ],
                    },
                },
            }
            response = self.run_hook(multi_edit_korean, tmpdir)
            self.assertEqual(response["decision"], "deny")
            self.assertIn(str(SKILL_PATH), response["reason"])

    def test_claude_post_tool_use_reminds_per_agent_and_resets_on_session_start(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            non_prose = {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-1",
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": os.path.join(tmpdir, "main.py"),
                    "old_string": "x = 1",
                    "new_string": "x = 2",
                },
            }
            self.assertIsNone(self.run_hook(non_prose, tmpdir))

            prose_edit = {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-1",
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": os.path.join(tmpdir, "main.py"),
                    "old_string": "x = 2",
                    "new_string": "# 재시도 횟수는 상한을 넘지 않는다.\nx = 2",
                },
            }
            first = self.run_hook(prose_edit, tmpdir)
            self.assertEqual(first["hookSpecificOutput"]["hookEventName"], "PostToolUse")
            self.assertIn(str(SKILL_PATH), first["hookSpecificOutput"]["additionalContext"])

            write_md = {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-1",
                "tool_name": "Write",
                "tool_input": {
                    "file_path": os.path.join(tmpdir, "README.md"),
                    "content": "# Docs\n",
                },
            }
            self.assertIsNone(self.run_hook(write_md, tmpdir))

            subagent_multi_edit = {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-1",
                "agent_id": "sub-1",
                "tool_name": "MultiEdit",
                "tool_input": {
                    "file_path": os.path.join(tmpdir, "service.kt"),
                    "edits": [
                        {"old_string": "val x = 1", "new_string": "val x = 2"},
                        {"old_string": "val msg = \"ok\"", "new_string": "val msg = \"완료\""},
                    ],
                },
            }
            sub = self.run_hook(subagent_multi_edit, tmpdir)
            self.assertEqual(sub["hookSpecificOutput"]["hookEventName"], "PostToolUse")
            self.assertIn(str(SKILL_PATH), sub["hookSpecificOutput"]["additionalContext"])

            session_reset = {
                "hook_event_name": "SessionStart",
                "session_id": "sess-1",
            }
            self.assertIsNone(self.run_hook(session_reset, tmpdir))

            after_reset = self.run_hook(write_md, tmpdir)
            self.assertEqual(after_reset["hookSpecificOutput"]["hookEventName"], "PostToolUse")
            self.assertIn(str(SKILL_PATH), after_reset["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
