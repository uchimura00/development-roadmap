"""成果物レビューの範囲と判定が、共通定義・案件記録に一致することを確認する。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from automation import evaluate, validate


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/deliverable-review/scripts/context.py"
EXAMPLES = ROOT / "process/examples"
DATA = validate.load_process(ROOT / "process")
PROJECT = ("--project", "project.json")
RECORDS = (*PROJECT, "--state", "state.json")


class ReviewTests(unittest.TestCase):
    def command(self, *args):
        return subprocess.run(
            [sys.executable, "-B", SCRIPT, *args], cwd=EXAMPLES,
            capture_output=True, text=True, check=False,
        )

    def context(self, *args):
        result = self.command(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_index_identifies_owners_of_each_deliverable(self):
        index = self.context(*PROJECT)
        self.assertEqual(index["version"], DATA["version"])
        self.assertEqual([d["id"] for d in index["deliverables"]],
                         [d["id"] for d in DATA["deliverables"]])
        for doc in index["deliverables"]:
            self.assertEqual(doc["taskIds"], [t["id"] for t in DATA["tasks"]
                                              if doc["id"] in t["deliverables"]])

    def test_whole_document_spans_phases_and_preserves_criteria(self):
        result = self.context("--deliverable", "DOC-07")
        expected = [t for t in DATA["tasks"] if "DOC-07" in t["deliverables"]]
        self.assertEqual([t["id"] for t in result["tasks"]], [t["id"] for t in expected])
        self.assertEqual({p["id"] for p in result["phases"]}, {t["phase"] for t in expected})
        for task, definition in zip(result["tasks"], expected):
            self.assertEqual(task["reviewCriteria"], definition["reviewCriteria"])
            self.assertIsNone(task["eligibility"])
        self.assertNotIn("dependencies", result)

    def test_intersection_preserves_related_tasks_as_references_only(self):
        result = self.context("--deliverable", "DOC-02", "--task", "R04", *PROJECT)
        self.assertEqual([t["id"] for t in result["tasks"]], ["R04"])
        self.assertEqual(result["deliverables"][0]["path"], "docs/Requirements.md")
        self.assertIn("R05", result["tasks"][0]["consumers"])
        self.assertIn("R09", result["tasks"][0]["sources"])
        self.assertEqual(result["relatedNodes"]["R09"]["documents"], {"DOC-10": "docs/research/"})
        self.assertEqual(result["dependencies"], [e for e in DATA["dependencies"]
                                                 if "R04" in (e["from"], e["to"])])

    def test_task_can_update_two_deliverables_or_be_cross_phase(self):
        defect = self.context("--task", "T03")
        self.assertEqual({d["id"] for d in defect["deliverables"]}, {"DOC-06", "DOC-07"})
        focused = self.context("--task", "T03", "--deliverable", "DOC-07")
        self.assertEqual([d["id"] for d in focused["deliverables"]], ["DOC-07"])
        change = self.context("--task", "M02")
        self.assertEqual(change["phases"], [])
        self.assertIsNone(change["tasks"][0]["phase"])

    def test_current_requirements_are_checked_separately(self):
        project = validate.read_json(EXAMPLES / "project.json")
        state = validate.read_json(EXAMPLES / "state.json")
        for requirement in ("REQ-01", "REQ-02", None):
            flags = ["--requirement", requirement] if requirement else []
            result = self.context("--task", "R05", *RECORDS, *flags)
            expected = evaluate.evaluate(DATA, project, state, requirement)["nodes"]["R05"]
            self.assertEqual(result["tasks"][0]["eligibility"], expected)
            self.assertNotIn("evidence", result)
            self.assertNotIn("nodes", result)

    def test_missing_record_does_not_override_project_decision(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "project.json"
            project = validate.read_json(EXAMPLES / "project.json")
            project["applicability"]["R09"] = {"state": "not-applicable", "reason": "対象なし"}
            target.write_text(json.dumps(project))
            task = self.context("--task", "R09", "--project", target)["tasks"][0]
            self.assertEqual(task["projectApplicability"]["state"], "not-applicable")
            self.assertIsNone(task["eligibility"])

    def test_invalid_filters_and_versions_have_no_partial_output(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            project = validate.read_json(EXAMPLES / "project.json")
            path.write_text(json.dumps({**project, "processVersion": "9.9.9"}))
            for args in (("--task", "R99"), ("--deliverable", "DOC-99"),
                         ("--task", "R05", "--deliverable", "DOC-10"),
                         ("--state", "state.json"), (*PROJECT, "--requirement", "REQ-01"),
                         (*RECORDS, "--requirement", "unknown"), ("--project", path)):
                with self.subTest(args=args):
                    result = self.command(*args)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")
                    self.assertNotIn("Traceback", result.stderr)
