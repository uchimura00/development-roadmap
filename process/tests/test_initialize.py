import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from automation import initialize as init, provision as gh, sync
from scripts.export import project_files


class InitialProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model = init.build()
        data = init.validate.load_process(ROOT / "process")
        fields = {name: {"id": name, "options": [dict(opt, id=name+str(i)) for i, opt in enumerate(opts)]}
                  for name, opts in init.definitions(model).items()}
        cls.config, cls.state, cls.stages, cls.plans = init.settings(
            "example/sample", "sample", "project", data, model, fields)
        cls.board = {"url": "https://github.com/users/example/projects/5"}

    def test_clean_state_and_coverage(self):
        self.assertFalse(self.state["nodes"])
        self.assertFalse(self.state["requirements"])
        self.assertFalse(self.config["applicability"])
        self.assertFalse(self.config["documents"])
        self.assertEqual(len(self.plans), 55)
        self.assertEqual(len(set(p["marker"] for p in self.plans)), 55)
        for p in self.plans:
            self.assertIn(p["marker"], p["body"])
            self.assertIn("完了条件", p["body"])
            self.assertEqual(dict(p["fields"])["Status"], "Status0")
            self.assertEqual("工程判定" in dict(p["fields"]), p["id"].startswith("G"))
        self.assertEqual(len(self.stages["stages"]), 48)

    def test_workflows_pinned_rules_and_issue_templates_match(self):
        pin = "0"*40
        numbers = {p["id"]: i for i, p in enumerate(self.plans, 1)}
        files = init.render_files(self.config, self.state, self.stages, self.plans, numbers,
                                  self.board, "example/roadmap", pin, "Sample")
        for script in ("project", "confirm"):
            content = files[".github/workflows/" + script + ".yml"]
            self.assertIn(pin, content)
            self.assertIn("example/sample", content)
            self.assertIn("example/roadmap", content)
        self.assertIn("issue_comment:", files[".github/workflows/project.yml"])
        self.assertIn("confirm-reviewed.yml@" + pin, files[".github/workflows/confirm.yml"])
        self.assertNotIn("pages.yml", files[".github/workflows/confirm.yml"])
        self.assertIn("uv venv --python 3.11", files[".github/roadmap/README.md"])
        self.assertNotIn("near-link", files[".github/roadmap/README.md"])
        for name in self.stages["stages"]:
            self.assertIn(json.dumps(name, ensure_ascii=False), files[".github/ISSUE_TEMPLATE/task.yml"])
        with TemporaryDirectory() as tmp:
            for name, content in files.items():
                init.write(Path(tmp) / name, content)
            sync.configure(Path(tmp) / ".github/roadmap/project.json")
            with self.assertRaises(ValueError):
                init.write(Path(tmp) / "AGENTS.md", "other")

    def test_dry_run_private_and_no_publication_by_default(self):
        args = init.parse(["example/sample", "--slug", "sample", "--title", "Sample", "--directory", "test"])
        self.assertFalse(args.public_project or args.apply)
        self.assertEqual(args.catalog, "off")
        counts = init.catalog_entry(self.config, self.board, "Sample", False)
        self.assertNotIn("repository", counts)
        details = init.catalog_entry(self.config, self.board, "Sample", True)
        self.assertEqual(details["documents"], [])
        self.assertEqual(len(list(project_files([details], ROOT / "public"))), 1)

    def test_resuming_reuses_issues_and_does_not_reset_existing_status(self):
        plan = self.plans[0]
        issue = {"node_id": "id", "number": 1, "body": plan["body"]}
        card = {"id": "item", "fieldValues": {"nodes": [
            {"field": {"id": name}, "optionId": "existing"} for name, _ in plan["fields"]]}}
        with patch.object(gh, "existing_cards", return_value={1: card}), patch.object(
                gh, "api", return_value=[issue]) as api, patch.object(gh, "graphql") as mutate:
            self.assertEqual(gh.populate(self.config, [plan], {}), {"P01": 1})
            self.assertEqual(api.call_count, 1)
            mutate.assert_not_called()
            with self.assertRaises(ValueError):
                gh.populate(self.config, self.plans[1:], {})

    def test_planning_views_and_fields_are_safe_to_resume(self):
        board = {"id":"p","url":"https://github.com/users/test/projects/1",
                 "fields":{"nodes":[{"id":k,"name":k,"dataType":gh.PLANNING.get(k,"OTHER")}
                                    for k in set(gh.TABLE_FIELDS + gh.BOARD_FIELDS)]},
                 "views":{"nodes":[{"number":1,"id":"b","layout":"BOARD_LAYOUT","name":"カンバン"},
                                   {"number":3,"id":"r","layout":"ROADMAP_LAYOUT","name":"Roadmap"}]}}
        with patch.object(gh,"graphql") as api:
            gh.planning_fields(board)
            api.assert_not_called()
            api.return_value = {"createProjectV2View":{"projectV2View":{"number":4}}}
            urls = gh.planning_views(board)
            self.assertEqual(api.call_count,2)
            self.assertTrue(urls["Roadmap"].endswith("/3"))
            self.assertTrue(urls["タスク一覧"].endswith("/4"))
            self.assertEqual(api.call_args.kwargs["v"]["configuration"]["visibleFieldIds"],gh.TABLE_FIELDS)
            self.assertEqual(list(gh.PRIORITY),["P0","P1","P2"])
            board["fields"]["nodes"] = []
            api.reset_mock()
            gh.planning_fields(board)
            self.assertEqual([c.kwargs["v"]["dataType"] for c in api.call_args_list],["DATE","DATE","NUMBER"])

    def test_never_populates_an_unrelated_directory(self):
        with TemporaryDirectory() as tmp, patch.object(gh, "repository") as create:
            with self.assertRaises(ValueError):
                init.prepare(Path(tmp), "example/sample", "sample", "Sample", False)
            create.assert_not_called()
