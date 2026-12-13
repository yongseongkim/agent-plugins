import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "plugins/ascii-system-diagram/skills/ascii-system-components/scripts"
VERIFY_SCRIPT = SCRIPTS_DIR / "verify_ascii.py"
SCAN_SCRIPT = SCRIPTS_DIR / "scan_repo.py"
RENDER_SCRIPT = SCRIPTS_DIR / "render_ascii.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class VerifyAsciiTests(unittest.TestCase):
    def test_clean_nested_ascii_diagram_passes_strict_check(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        diagram = "\n".join(
            [
                "+--------------------------------------+",
                "| System: Shelf                        |",
                "|                                      |",
                "|   +-----------+      +-----------+   |",
                "|   | Website   |      | Server    |   |",
                "|   +-----------+      +-----------+   |",
                "|          |                 ^         |",
                "|          +---[actions]-----+         |",
                "+--------------------------------------+",
                "",
                "Legend:",
                "  Website : 사용자 웹 화면",
                "  Server  : API 및 비즈니스 규칙",
            ]
        )
        findings = verify.verify_diagram(diagram)
        self.assertEqual(findings, [])

    def test_detects_box_misalignment_wide_chars_tabs_width_and_secrets(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        broken = "\n".join(
            [
                "+--------------+",
                "| 사용자 서버 |",
                "+--------------+",
                "A\t--HTTPS--> B",
                "token = 'sk-proj-abcdefghijklmnopqrstuvwxyz123456'",
                "+" + "-" * 95 + "+",
                "|" + " " * 95 + "|",
                "+" + "-" * 95 + "+",
            ]
        )
        findings = verify.verify_diagram(broken, max_width=88)
        codes = {f.code for f in findings}
        self.assertIn("wide-char-in-aligned-box", codes)
        self.assertIn("box-border-mismatch", codes)
        self.assertIn("tab-character", codes)
        self.assertIn("secret-detected", codes)
        self.assertIn("line-too-wide", codes)

    def test_single_line_korean_flow_is_allowed_while_unlabelled_arrow_warns(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        labelled_flow = "앱 --HTTP--> ALB --gRPC--> server"
        self.assertEqual(verify.verify_diagram(labelled_flow), [])

        unlabelled_flow = "앱 --> ALB --> server"
        findings = verify.verify_diagram(unlabelled_flow)
        self.assertEqual([f.code for f in findings], ["unlabelled-arrow"])
        self.assertEqual(findings[0].severity, "warning")

        # Legend right after a Markdown code fence satisfies the arrow rule.
        with_context = verify.verify_diagram(
            unlabelled_flow,
            context_after="화살표(`-->`)는 요청 전달 순서입니다.",
        )
        self.assertEqual(with_context, [])

        # Node text containing "데이터 흐름" must not silence unlabelled-arrow warnings.
        node_text_only = "design (데이터 흐름) --> build (실행 순서)"
        self.assertEqual(
            [f.code for f in verify.verify_diagram(node_text_only)],
            ["unlabelled-arrow"],
        )

    def test_unicode_box_and_unclosed_box_checks(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        good_unicode = "\n".join(
            [
                "┌─────────┐",
                "│ Server  │",
                "└─────────┘",
            ]
        )
        self.assertEqual(verify.verify_diagram(good_unicode), [])

        unclosed = "\n".join(
            [
                "+---------+",
                "| Server  |",
            ]
        )
        findings = verify.verify_diagram(unclosed)
        self.assertEqual([f.code for f in findings], ["unclosed-box"])

    def test_allow_wide_in_boxes_still_enforces_exact_visual_width(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        # "서버" has visual width 4; total inner width 10 => " 서버     " (1 + 4 + 5 = 10)
        aligned_ko = "\n".join(
            [
                "+----------+",
                "| 서버     |",
                "+----------+",
            ]
        )
        self.assertEqual(
            verify.verify_diagram(aligned_ko, allow_wide_in_boxes=True),
            [],
        )

        # Misaligned right wall by 1 cell even with allow_wide_in_boxes=True
        misaligned_ko = "\n".join(
            [
                "+----------+",
                "| 서버      |",
                "+----------+",
            ]
        )
        findings = verify.verify_diagram(misaligned_ko, allow_wide_in_boxes=True)
        self.assertEqual([f.code for f in findings], ["box-border-mismatch"])

    def test_markdown_extraction_ignores_code_fences_and_cli_reports_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            md_path = Path(tmpdir) / "README.md"
            md_path.write_text(
                "\n".join(
                    [
                        "# Demo",
                        "",
                        "```sh",
                        "echo 'A --> B'",
                        "```",
                        "",
                        "```text",
                        "+--------+",
                        "| Server  |",
                        "+--------+",
                        "```",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(VERIFY_SCRIPT), str(md_path), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            report = json.loads(result.stdout)
            self.assertEqual(report["diagrams_checked"], 1)
            codes = [item["code"] for item in report["findings"]]
            self.assertIn("box-border-mismatch", codes)


def _git(cwd: Path, *args: str) -> None:
    env = {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    res = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        env=env,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {res.stderr}")


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


class ScanRepoTests(unittest.TestCase):
    def test_scans_imports_tables_hosts_env_keys_and_git_diff_edge_deltas(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _write_files(
                repo,
                {
                    "package.json": json.dumps(
                        {"name": "shelf", "dependencies": {"stripe": "^14.0.0", "next": "^15.0.0"}}
                    ),
                    "web/page.ts": "import { borrowBook } from '../server/loans';\nexport const p = borrowBook;\n",
                    "server/loans.ts": (
                        "import { queryBooks } from '../db/client';\n"
                        "import Stripe from 'stripe';\n"
                        "const key = process.env.STRIPE_API_KEY;\n"
                        "const url = 'https://api.stripe.com/v1/charges';\n"
                        "export function borrowBook() { return [queryBooks(), Stripe, key, url]; }\n"
                    ),
                    "server/notify.ts": "export function sendReminder() { return true; }\n",
                    "db/client.ts": "export function queryBooks() { return []; }\n",
                    "db/schema.sql": (
                        "CREATE TABLE books (\n"
                        "  id INT PRIMARY KEY,\n"
                        "  title TEXT NOT NULL\n"
                        ");\n"
                        "CREATE TABLE loans (\n"
                        "  id INT PRIMARY KEY,\n"
                        "  book_id INT REFERENCES books(id)\n"
                        ");\n"
                    ),
                },
            )
            _git(repo, "init", "-b", "main")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # Second commit adds a new import edge from server/loans.ts -> server/notify.ts
            (repo / "server/loans.ts").write_text(
                "import { queryBooks } from '../db/client';\n"
                "import { sendReminder } from './notify';\n"
                "import Stripe from 'stripe';\n"
                "const key = process.env.STRIPE_API_KEY;\n"
                "const url = 'https://api.stripe.com/v1/charges';\n"
                "export function borrowBook() { sendReminder(); return [queryBooks(), Stripe, key, url]; }\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "wire reminder notification")

            result = subprocess.run(
                [sys.executable, str(SCAN_SCRIPT), str(repo), "--commits", "1", "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            report = json.loads(result.stdout)

            # Facts: files, external hosts, env keys (key names only), tables with FK
            self.assertIn("api.stripe.com", report["external_hosts"])
            self.assertIn("STRIPE_API_KEY", report["env_keys"])
            table_names = {t["name"] for t in report["tables"]}
            self.assertEqual(table_names, {"books", "loans"})
            loans_table = next(t for t in report["tables"] if t["name"] == "loans")
            self.assertIn(["book_id", "books"], loans_table["fks"])

            # Module connections include web -> server and server -> db
            conn_pairs = {(c["from"], c["to"]) for c in report["connections"]}
            self.assertIn(("web", "server"), conn_pairs)
            self.assertIn(("server", "db"), conn_pairs)

            # Git diff facts capture modified file and newly added import edge
            git_facts = report["git_diff"]
            self.assertIsNotNone(git_facts)
            changed_paths = {f["path"] for f in git_facts["files"]}
            self.assertIn("server/loans.ts", changed_paths)
            self.assertIn(["server/loans.ts", "server/notify.ts"], git_facts["added_edges"])


class RenderAsciiTests(unittest.TestCase):
    def _sample_model(self) -> dict:
        return {
            "name": "Shelf",
            "exclude": ["tests/**"],
            "root": {
                "id": "world",
                "kind": "world",
                "name": "Shelf",
                "children": [
                    {"id": "members", "kind": "actor", "name": "Members", "summary": "도서를 빌리고 빌려주는 사용자"},
                    {
                        "id": "shelf",
                        "kind": "system",
                        "name": "Shelf",
                        "summary": "이웃 간 도서 대여 서비스",
                        "children": [
                            {
                                "id": "web",
                                "kind": "container",
                                "name": "Website",
                                "summary": "사용자 웹 화면",
                                "children": [
                                    {
                                        "id": "web-browse",
                                        "name": "Browse",
                                        "summary": "도서 검색과 상세 화면",
                                        "paths": ["web/**"],
                                    }
                                ],
                            },
                            {
                                "id": "server",
                                "kind": "container",
                                "name": "Server",
                                "summary": "대여 규칙과 알림 처리",
                                "children": [
                                    {
                                        "id": "srv-loans",
                                        "name": "Loans",
                                        "summary": "대여 가능 여부와 대출 기록",
                                        "paths": ["server/loans.ts"],
                                    },
                                    {
                                        "id": "srv-notify",
                                        "name": "Notify",
                                        "summary": "반납 알림 발송",
                                        "paths": ["server/notify.ts"],
                                    },
                                ],
                            },
                            {
                                "id": "shared",
                                "quiet": True,
                                "name": "Shared utils",
                                "summary": "날짜·문자열 공용 헬퍼",
                                "paths": ["shared/**"],
                            },
                            {
                                "id": "db",
                                "kind": "datastore",
                                "tables": True,
                                "name": "Database",
                                "summary": "도서와 대여 이력 저장소",
                                "paths": ["db/**"],
                            },
                        ],
                    },
                    {
                        "id": "outside",
                        "kind": "outside",
                        "name": "Outside services",
                        "summary": "외부 결제 서비스",
                        "children": [
                            {
                                "id": "ext-stripe",
                                "kind": "external",
                                "name": "Stripe",
                                "summary": "멤버십 결제 처리",
                                "detect": {"packages": ["stripe"], "hosts": "api\\.stripe\\.com", "label": "API"},
                            }
                        ],
                    },
                ],
            },
            "links": [
                {"from": "members", "to": "web", "label": "HTTPS"},
                {"from": "ext-stripe", "to": "server", "label": "webhook"},
            ],
            "labels": [
                {"from": "web/**", "to": "server/**", "label": "actions"},
                {"from": "**", "to": "db/**", "label": "SQL"},
            ],
        }

    def test_pure_model_containers_view_passes_strict_verifier(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        with tempfile.TemporaryDirectory() as tmpdir:
            model_path = Path(tmpdir) / "model.json"
            model = self._sample_model()
            model["links"].extend(
                [
                    {"from": "web", "to": "server", "label": "actions"},
                    {"from": "server", "to": "db", "label": "SQL"},
                    {"from": "server", "to": "ext-stripe", "label": "API"},
                ]
            )
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

            res = subprocess.run(
                [sys.executable, str(RENDER_SCRIPT), str(model_path), "--view", "containers"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = res.stdout
            for token in ("Members", "Website", "Server", "Database", "Stripe", "Quiet:", "Legend:"):
                self.assertIn(token, out)
            self.assertIn("--HTTPS-->", out)
            self.assertIn("--actions-->", out)
            self.assertIn("--SQL-->", out)
            self.assertIn("--webhook-->", out)
            # Every rendered diagram must pass strict verification (alignment, width <= 88, no Korean in boxes).
            self.assertEqual(verify.verify_diagram(out), [])

    def test_glob_to_regex_preserves_dot_directories_while_stripping_dot_slash(self):
        common = load_module("_ascii_common", SCRIPTS_DIR / "_ascii_common.py")
        dot_dir = common.glob_to_regex(".github/**")
        self.assertIsNotNone(dot_dir.match(".github/workflows/ci.yml"))
        self.assertIsNone(dot_dir.match("github/workflows/ci.yml"))

        rel_prefix = common.glob_to_regex("./src/*.py")
        self.assertIsNotNone(rel_prefix.match("src/app.py"))

    def test_cross_language_jpa_entity_does_not_link_frontend_and_fan_in_edges_group(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _write_files(
                repo,
                {
                    # Nested worktree under .claude must be skipped automatically.
                    ".claude/worktrees/exp/server/Ride.kt": "@Entity\nclass Ride(val id: Long)\n",
                    # Frontend TS mentions class name "Ride" as a UI type — must NOT link to JPA DB!
                    "frontend/app.ts": "export interface Ride { id: number; }\nexport const x: Ride = { id: 1 };\n",
                    "api/RideController.kt": "package app.api\nimport app.domain.Ride\nclass RideController { val r: Ride? = null }\n",
                    "worker/RideWorker.kt": "package app.worker\nimport app.domain.Ride\nclass RideWorker { val r: Ride? = null }\n",
                    "domain/Ride.kt": "package app.domain\nimport jakarta.persistence.Entity\n@Entity\nclass Ride(val id: Long)\n",
                },
            )
            model = {
                "name": "MiniRide",
                "root": {
                    "id": "world",
                    "kind": "world",
                    "name": "MiniRide",
                    "children": [
                        {
                            "id": "sys",
                            "kind": "system",
                            "name": "MiniRide",
                            "children": [
                                {"id": "fe", "kind": "container", "name": "Admin Web", "paths": ["frontend/**"]},
                                {"id": "api", "kind": "container", "name": "Core API", "paths": ["api/**"]},
                                {"id": "wrk", "kind": "container", "name": "Worker", "paths": ["worker/**"]},
                                {"id": "dom", "kind": "container", "name": "Domain", "paths": ["domain/**"]},
                                {"id": "db", "kind": "datastore", "tables": True, "name": "Primary DB"},
                            ],
                        }
                    ],
                },
                "links": [
                    {"from": "fe", "to": "api", "label": "REST"},
                    {"from": "api", "to": "dom", "label": "domain"},
                    {"from": "wrk", "to": "dom", "label": "domain"},
                ],
            }
            model_path = repo / "model.json"
            model_path.write_text(json.dumps(model), encoding="utf-8")

            res = subprocess.run(
                [sys.executable, str(RENDER_SCRIPT), str(model_path), "--repo", str(repo), "--view", "containers"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = res.stdout
            # Frontend TS must NOT be falsely linked to Primary DB via JVM @Entity symbol "Ride".
            self.assertNotIn("Admin Web --SQL--> Primary DB", out)
            # Fan-in edges sharing destination + label collapse onto one line.
            self.assertIn("Core API, Worker --SQL--> Primary DB", out)
            self.assertEqual(verify.verify_diagram(out), [])

    def test_runtime_boundary_places_client_on_top_and_external_datastore_below_system(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _write_files(
                repo,
                {
                    "frontend/app.ts": "export const ui = true;\n",
                    "api/handler.py": "from domain import service\n",
                    "domain/service.py": "SQL = 'SELECT * FROM orders'\n",
                    "db/schema.sql": "CREATE TABLE orders (id INT PRIMARY KEY, amount INT);\n",
                },
            )
            model = {
                "name": "Orders Backend",
                "root": {
                    "id": "world",
                    "kind": "world",
                    "name": "Orders Backend",
                    "children": [
                        {
                            "id": "web-spa",
                            "kind": "client",
                            "name": "Admin Web (SPA)",
                            "summary": "브라우저 운영 웹 앱",
                            "paths": ["frontend/**"],
                        },
                        {
                            "id": "backend",
                            "kind": "system",
                            "name": "Orders Backend",
                            "children": [
                                {"id": "api", "kind": "container", "name": "Core API", "paths": ["api/**"]},
                                {"id": "dom", "kind": "container", "name": "Domain Core", "paths": ["domain/**"]},
                            ],
                        },
                        {
                            "id": "db",
                            "kind": "datastore",
                            "tables": True,
                            "name": "Primary DB",
                            "summary": "관리형 MySQL",
                            "paths": ["db/**"],
                        },
                        {
                            "id": "outside",
                            "kind": "outside",
                            "name": "Outside",
                            "children": [
                                {"id": "ext-sqs", "kind": "external", "name": "AWS SQS", "summary": "비동기 큐"},
                            ],
                        },
                    ],
                },
                "links": [
                    {"from": "web-spa", "to": "api", "label": "REST"},
                    {"from": "api", "to": "dom", "label": "domain"},
                    {"from": "dom", "to": "ext-sqs", "label": "AWS SDK"},
                ],
            }
            model_path = repo / "model.json"
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

            res = subprocess.run(
                [sys.executable, str(RENDER_SCRIPT), str(model_path), "--repo", str(repo), "--view", "containers"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            out = res.stdout
            # Client appears above System frame, external datastore appears below System frame.
            sys_idx = out.index("System: Orders Backend")
            client_idx = out.index("Admin Web (SPA)")
            db_idx = out.index("(DB) Primary DB (1 table)")
            sqs_idx = out.index("AWS SQS")
            self.assertLess(client_idx, sys_idx)
            self.assertGreater(db_idx, sys_idx)
            # External datastore sits below the outgoing gateway alongside AWS SQS.
            self.assertIn("Domain Core --SQL--> Primary DB", out)
            self.assertIn("Core API (1 file)", out)
            self.assertGreater(db_idx, out.index("Domain Core --SQL--> Primary DB"))
            self.assertLess(abs(db_idx - sqs_idx), 200)
            self.assertEqual(verify.verify_diagram(out), [])

    def test_system_boundary_bundles_high_fanin_external_edges_and_renders_scenario_flows(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _write_files(
                repo,
                {
                    "api/app.py": "SQL = 'SELECT * FROM orders'\n",
                    "billing/app.py": "SQL = 'SELECT * FROM orders'\n",
                    "worker/app.py": "SQL = 'SELECT * FROM orders'\n",
                    "db/schema.sql": "CREATE TABLE orders (id INT PRIMARY KEY);\n",
                },
            )
            _git(repo, "init", "-b", "main")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")
            (repo / "worker/app.py").write_text("SQL = 'UPDATE orders SET id = 1'\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "update worker query")

            model = {
                "name": "Order System",
                "root": {
                    "id": "world",
                    "kind": "world",
                    "name": "Order System",
                    "children": [
                        {"id": "app", "kind": "client", "name": "Mobile App"},
                        {
                            "id": "sys",
                            "kind": "system",
                            "name": "Order Backend",
                            "children": [
                                {"id": "api", "kind": "container", "name": "Core API", "paths": ["api/**"]},
                                {"id": "billing", "kind": "container", "name": "Billing", "paths": ["billing/**"]},
                                {"id": "worker", "kind": "container", "name": "Worker", "paths": ["worker/**"]},
                            ],
                        },
                        {"id": "db", "kind": "datastore", "tables": True, "name": "Primary DB", "paths": ["db/**"]},
                        {
                            "id": "outside",
                            "kind": "outside",
                            "name": "Outside",
                            "children": [
                                {"id": "sqs", "kind": "external", "name": "AWS SQS"},
                            ],
                        },
                    ],
                },
                "links": [
                    {"from": "app", "to": "api", "label": "HTTPS"},
                    {"from": "api", "to": "billing", "label": "gRPC"},
                    {"from": "api", "to": "sqs", "label": "SQS"},
                    {"from": "worker", "to": "sqs", "label": "SQS"},
                ],
                "flows": [
                    {
                        "id": "checkout",
                        "name": "Order Checkout",
                        "summary": "주문 접수 후 비동기 정산 처리",
                        "steps": [
                            {"phase": "1. 주문 접수", "from": "app", "to": "api", "label": "HTTPS", "note": "주문 요청"},
                            {"from": "api", "to": "billing", "label": "gRPC", "note": "금액 산정"},
                            {"from": "api", "to": "sqs", "label": "SQS", "note": "정산 작업 발행"},
                            {
                                "phase": "2. 비동기 정산",
                                "from": "worker",
                                "to": "sqs",
                                "label": "poll",
                                "arrow": "left",
                                "note": "정산 작업 수신",
                            },
                            {"from": "worker", "to": "db", "label": "SQL", "note": "주문 정산 상태 갱신"},
                        ],
                    }
                ],
            }
            model_path = repo / "model.json"
            model_path.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

            # 1. Containers view bundles 3+ containers sharing Primary DB into "Order Backend --SQL--> Primary DB"
            #    while keeping 2-container edge to AWS SQS specific ("Core API, Worker --SQS--> AWS SQS").
            containers = subprocess.run(
                [sys.executable, str(RENDER_SCRIPT), str(model_path), "--repo", str(repo), "--view", "containers"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(containers.returncode, 0, msg=containers.stderr)
            self.assertIn("Order Backend --SQL--> Primary DB", containers.stdout)
            self.assertIn("Core API, Worker --SQS--> AWS SQS", containers.stdout)
            self.assertEqual(verify.verify_diagram(containers.stdout), [])

            # 2. Flow view renders participants, phases, numbered steps, reverse poll arrow, and [CHANGED] tag on worker steps.
            flow = subprocess.run(
                [
                    sys.executable,
                    str(RENDER_SCRIPT),
                    str(model_path),
                    "--repo",
                    str(repo),
                    "--view",
                    "flow",
                    "--target",
                    "checkout",
                    "--commits",
                    "1",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(flow.returncode, 0, msg=flow.stderr)
            self.assertIn("Flow: Order Checkout", flow.stdout)
            self.assertIn("[1. 주문 접수]", flow.stdout)
            self.assertIn("[2. 비동기 정산]", flow.stdout)
            self.assertIn("<--poll--", flow.stdout)
            self.assertIn("[CHANGED]", flow.stdout)
            self.assertEqual(verify.verify_diagram(flow.stdout), [])

    def test_repo_grounded_drill_datastore_and_diff_overlay(self):
        verify = load_module("verify_ascii", VERIFY_SCRIPT)
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = Path(tmpdir)
            _write_files(
                repo,
                {
                    "web/page.ts": "import { borrowBook } from '../server/loans';\nimport { fmt } from '../shared/fmt';\nexport const p = [borrowBook, fmt];\n",
                    "server/loans.ts": (
                        "import { queryBooks } from '../db/client';\n"
                        "import { fmt } from '../shared/fmt';\n"
                        "import Stripe from 'stripe';\n"
                        "export function borrowBook() { return [queryBooks(), fmt(), Stripe]; }\n"
                    ),
                    "server/notify.ts": "export function sendReminder() { return true; }\n",
                    "shared/fmt.ts": "export function fmt() { return ''; }\n",
                    "db/client.ts": "export function queryBooks() { return []; }\n",
                    "db/schema.sql": (
                        "CREATE TABLE books (id INT PRIMARY KEY, title TEXT);\n"
                        "CREATE TABLE loans (id INT PRIMARY KEY, book_id INT REFERENCES books(id));\n"
                    ),
                },
            )
            _git(repo, "init", "-b", "main")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # Commit 2: loans starts calling notify
            (repo / "server/loans.ts").write_text(
                "import { queryBooks } from '../db/client';\n"
                "import { sendReminder } from './notify';\n"
                "import { fmt } from '../shared/fmt';\n"
                "import Stripe from 'stripe';\n"
                "export function borrowBook() { sendReminder(); return [queryBooks(), fmt(), Stripe]; }\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "connect loans to notify")

            model_path = repo / "model.json"
            model_path.parent.mkdir(parents=True, exist_ok=True)
            model_path.write_text(json.dumps(self._sample_model(), ensure_ascii=False), encoding="utf-8")

            # 1. Repo-grounded containers view derives web->server (actions), server->db (SQL), server->Stripe (API),
            #    suppresses quiet hub arrows to shared/fmt.ts, and must NOT fabricate web->db from import path "../server/loans".
            containers = subprocess.run(
                [sys.executable, str(RENDER_SCRIPT), str(model_path), "--repo", str(repo), "--view", "containers"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(containers.returncode, 0, msg=containers.stderr)
            self.assertIn("--actions-->", containers.stdout)
            self.assertIn("--SQL-->", containers.stdout)
            self.assertIn("--API-->", containers.stdout)
            self.assertNotIn("--> Shared utils", containers.stdout)
            self.assertNotIn("Website --SQL--> Database", containers.stdout)
            self.assertEqual(verify.verify_diagram(containers.stdout), [])

            # 2. Drill-down into server shows Loans -> Notify with [NEW] edge delta when --commits 1 is passed,
            #    and preserves container-level incoming webhook (Stripe --webhook--> Server).
            drill = subprocess.run(
                [
                    sys.executable,
                    str(RENDER_SCRIPT),
                    str(model_path),
                    "--repo",
                    str(repo),
                    "--view",
                    "drill",
                    "--target",
                    "server",
                    "--commits",
                    "1",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(drill.returncode, 0, msg=drill.stderr)
            self.assertIn("Loans", drill.stdout)
            self.assertIn("Notify", drill.stdout)
            self.assertIn("[NEW]", drill.stdout)
            self.assertIn("Stripe --webhook--> Server", drill.stdout)
            self.assertEqual(verify.verify_diagram(drill.stdout), [])

            # 3. Drill-down into datastore shows detected SQL tables, exact FK column (book_id), and columns.
            db_drill = subprocess.run(
                [
                    sys.executable,
                    str(RENDER_SCRIPT),
                    str(model_path),
                    "--repo",
                    str(repo),
                    "--view",
                    "drill",
                    "--target",
                    "db",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(db_drill.returncode, 0, msg=db_drill.stderr)
            self.assertIn("books", db_drill.stdout)
            self.assertIn("loans", db_drill.stdout)
            self.assertIn("loans.book_id --FK--> books", db_drill.stdout)
            self.assertIn("title", db_drill.stdout)
            self.assertEqual(verify.verify_diagram(db_drill.stdout), [])

            # 4. Diff view highlights changed container (Server) and auto-expands it.
            diff_view = subprocess.run(
                [
                    sys.executable,
                    str(RENDER_SCRIPT),
                    str(model_path),
                    "--repo",
                    str(repo),
                    "--view",
                    "diff",
                    "--commits",
                    "1",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(diff_view.returncode, 0, msg=diff_view.stderr)
            self.assertIn("Server", diff_view.stdout)
            self.assertIn("Loans", diff_view.stdout)
            self.assertIn("Notify", diff_view.stdout)
            self.assertIn("[NEW]", diff_view.stdout)
            # Each diagram section in diff view must pass strict verification.
            for section in diff_view.stdout.split("\n---\n"):
                self.assertEqual(verify.verify_diagram(section), [])


if __name__ == "__main__":
    unittest.main()
