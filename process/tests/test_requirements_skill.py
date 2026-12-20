"""要件定義 Skill が案件の版・対象タスク・判定結果を取り違えないことを確認する。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from automation import validate


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/requirements-engineering/scripts/context.py"
DATA = validate.load_process(ROOT / "process")
PROJECT = ("--project", "project.json")
RECORDS = (*PROJECT, "--state", "state.json")


class RequirementsSkillTests(unittest.TestCase):
    def command(self, *args):
        return subprocess.run(
            [sys.executable, "-B", SCRIPT, *args], cwd=ROOT / "process/examples",
            capture_output=True, text=True, check=False,
        )

    def context(self, *args):
        result = self.command(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_index_comes_from_requirements_phase(self):
        index = self.context()
        self.assertEqual(index["version"], DATA["version"])
        self.assertEqual([t["id"] for t in index["tasks"]],
                         [t["id"] for t in DATA["tasks"] if t["phase"] == "PH-02"])
        self.assertEqual(index["gate"]["id"], index["phase"]["gate"])

    def test_source_definitions_are_selected_without_expanding_the_assignment(self):
        for key in ("R04", "R05", "R09"):
            with self.subTest(task=key):
                result = self.context("--task", key, *PROJECT)
                task = next(t for t in DATA["tasks"] if t["id"] == key)
                self.assertEqual(result["task"], task)
                self.assertEqual(result["dependencies"],
                                 [e for e in DATA["dependencies"] if e["to"] == key])
                self.assertEqual([d["id"] for d in result["deliverables"]], task["deliverables"])
                self.assertIsNone(result["eligibility"])
                self.assertNotIn("tasks", result)

    def test_document_mapping_and_decision_are_project_specific(self):
        verification = self.context("--task", "R09", *PROJECT)
        self.assertEqual(verification["deliverables"][0]["path"], "docs/research/")
        self.assertEqual(verification["projectApplicability"]["state"], "applicable")
        unconfigured = self.context("--task", "R09")
        self.assertIsNone(unconfigured["projectApplicability"])
        self.assertIsNone(unconfigured["deliverables"][0]["path"])
        self.assertIsNone(unconfigured["eligibility"])

    def test_requirement_selection_uses_the_shared_evaluation(self):
        for key, expected in (("REQ-01", True), ("REQ-02", False), (None, False)):
            with self.subTest(requirement=key):
                args = ["--requirement", key] if key else []
                result = self.context("--task", "R05", *RECORDS, *args)
                self.assertTrue(result["eligibility"]["canStart"])
                self.assertEqual(result["eligibility"]["canFinalize"], expected)
                self.assertFalse(result["eligibility"]["confirmed"])
                self.assertNotIn("evidence", result)
                self.assertNotIn("nodes", result)

    def test_invalid_scope_or_missing_input_does_not_produce_a_decision(self):
        for args in (("--task", "B03"), ("--task", "R99"), ("--state", "state.json"),
                     ("--requirement", "REQ-01", *PROJECT), (*RECORDS, "--requirement", "unknown")):
            with self.subTest(args=args):
                result = self.command(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)

    def test_rejects_another_process_version_even_without_records(self):
        project = validate.read_json(ROOT / "process/examples/project.json")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            path.write_text(json.dumps({**project, "processVersion": "9.9.9"}))
            result = self.command("--task", "R04", "--project", path)
            self.assertEqual(result.returncode, 1)
            self.assertIn("processVersion", result.stderr)
            self.assertEqual(result.stdout, "")
