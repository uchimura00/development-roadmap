"""共通定義の整合性と、読み取り専用の検証コマンドを確認する。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from automation import validate


ROOT = Path(__file__).resolve().parents[1]


def example(name):
    return json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf-8"))


class DefinitionTests(unittest.TestCase):
    def setUp(self):
        self.data = example("process")
        self.edges = self.data["dependencies"]

    def errors(self):
        return "\n".join(validate.validate_process(self.data))

    def test_current_definition_and_project(self):
        data = validate.load_process(ROOT)
        self.assertEqual(validate.validate_process(data), [])
        self.assertEqual(validate.validate_project(data, example("project")), [])

    def test_example_allows_separate_start_and_finalize(self):
        self.assertEqual(self.errors(), "")

    def test_schema_fails_before_traversal(self):
        del self.data["tasks"][0]["deliverables"]
        self.edges[1]["requiredState"] = "draft"
        message = self.errors()
        self.assertIn("tasks.json[0]", message)
        self.assertIn("deliverables", message)
        self.assertIn("dependencies.json[1]", message)

    def test_duplicate_ids_with_different_names(self):
        for key in ("phases", "gates", "tasks", "deliverables"):
            with self.subTest(key=key):
                items = self.data[key]
                items.append({**items[0], "name": "別の名称"})
                message = self.errors()
                self.assertIn(f"{key}.json[{len(items) - 1}]", message)
                self.assertIn(items[0]["id"], message)
                items.pop()

    def test_missing_ids_across_files(self):
        self.data["phases"][0]["gate"] = "G99"
        self.data["tasks"][0].update(phase="PH-99", deliverables=["DOC-99"])
        self.edges.append({**self.edges[3], "from": "R98", "to": "G98"})
        message = self.errors()
        for missing in ("G99", "PH-99", "DOC-99", "R98", "G98"):
            self.assertIn(missing, message)

    def test_gate_has_exactly_one_phase(self):
        self.data["phases"].append({**self.data["phases"][0], "id": "PH-03"})
        self.data["gates"].append({**self.data["gates"][0], "id": "G03"})
        message = self.errors()
        self.assertIn("G02", message)
        self.assertIn("G03", message)

    def test_duplicate_relation_and_self_dependency(self):
        self.edges.append({**self.edges[0], "reason": "説明のみ変更"})
        self.edges.append({**self.edges[0], "to": "R04"})
        message = self.errors()
        self.assertIn("重複", message)
        self.assertIn("自己参照", message)

    def test_draft_feedback_only_blocks_when_confirmation_is_required(self):
        data = validate.load_process(ROOT)
        edge = next(d for d in data["dependencies"]
                    if (d["from"], d["to"], d["timing"]) == ("B11", "B12", "start"))
        self.assertEqual(edge["requiredState"], "draft")
        edge["requiredState"] = "confirmed"
        message = "\n".join(validate.validate_process(data))
        self.assertIn("循環", message)
        self.assertIn("B11.確定", message)
        self.assertIn("B12.着手", message)

    def test_mutual_draft_requires_both_to_start_first(self):
        self.edges.append({**self.edges[0], "from": "R05", "to": "R04"})
        self.assertIn("循環", self.errors())

    def test_reference_does_not_block_but_must_exist(self):
        self.edges.append({"from": "G02", "to": "R04", "timing": "reference",
                           "applicability": "required", "scope": "project", "reason": "参考資料"})
        self.assertEqual(self.errors(), "")
        self.edges[-1]["from"] = "G99"
        self.assertIn("G99", self.errors())

    def test_cycle_through_gate_and_verification(self):
        self.edges.append({**self.edges[4], "from": "G02", "to": "R09"})
        message = self.errors()
        for node in ("R09", "R04", "R05", "G02"):
            self.assertIn(f"{node}.確定", message)

    def test_project_version_and_references(self):
        project = example("project")
        project["processVersion"] = "9.9.9"
        project["documents"]["DOC-99"] = "docs/"
        project["applicability"]["R99"] = {"state": "undecided"}
        project["applicability"]["R04"] = {"state": "not-applicable", "reason": "省略"}
        message = "\n".join(validate.validate_project(self.data, project))
        for value in ("9.9.9", self.data["version"], "DOC-99", "R99", "R04"):
            self.assertIn(value, message)

    def test_conditional_task_can_remain_undecided(self):
        for decisions in ({}, {"R09": {"state": "undecided"}}):
            project = {**example("project"), "applicability": decisions}
            self.assertEqual(validate.validate_project(self.data, project), [])

    def test_invalid_project_is_not_skipped(self):
        for value in (None, {}, {"processVersion": "invalid"}):
            self.assertTrue(validate.validate_project(self.data, value))

    def test_project_values_are_not_dumped_on_schema_failure(self):
        project = {**example("project"), "other": "案件固有の非公開値"}
        message = "\n".join(validate.validate_project(self.data, project))
        self.assertIn("other", message)
        self.assertNotIn(project["other"], message)


class CommandTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", ROOT.parent / "automation/validate.py", *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_default_process_is_independent_of_current_directory(self):
        result = self.run_cli("--project", "examples/project.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn((ROOT / "VERSION").read_text().strip(), result.stdout)

    def test_custom_directory_reports_cycle_without_writing(self):
        data = example("process")
        data["dependencies"].append({**data["dependencies"][0], "from": "R05", "to": "R04"})
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "VERSION").write_text(data.pop("version"))
            for name, rows in data.items():
                (directory / f"{name}.json").write_text(json.dumps(rows))
            before = {p.name: p.read_bytes() for p in directory.iterdir()}
            result = self.run_cli("--process-dir", directory)
            self.assertEqual(result.returncode, 1)
            self.assertIn("循環", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertEqual(before, {p.name: p.read_bytes() for p in directory.iterdir()})

    def test_missing_file_and_malformed_input(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "tasks.json"
            (path.parent / "VERSION").write_text("0.1.0\n")
            result = self.run_cli("--process-dir", tmp)
            self.assertEqual(result.returncode, 1)
            self.assertIn("phases.json", result.stderr)
            for content in ("[", '{"id":"one","id":"two"}', "NaN"):
                path.write_text(content)
                with self.assertRaisesRegex(ValueError, "tasks.json"):
                    validate.read_json(path)

    def test_incompatible_project_fails_with_file_name(self):
        with TemporaryDirectory() as tmp:
            project = Path(tmp) / "other.json"
            project.write_text(json.dumps({**example("project"), "processVersion": "9.9.9"}))
            result = self.run_cli("--project", project)
            self.assertEqual(result.returncode, 1)
            self.assertIn("other.json", result.stderr)
            self.assertIn("processVersion", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
