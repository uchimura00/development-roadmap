import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import call, patch

from automation import sync


def write_project(directory, repository="example/app", prefix="first"):
    project = {
        "repository": repository,
        "id": f"{prefix}-project",
        "fields": {"タスク": f"{prefix}-task", "工程": f"{prefix}-phase", "Status": f"{prefix}-status"},
        "statuses": {f"{prefix}-{i}": status for i, status in enumerate(
            ["Backlog", "Ready", "In progress", "In review", "Done"])},
        "stagesFile": f"{prefix}-stages.json",
    }
    stages = {
        "groupField": f"{prefix}-group",
        "phases": {"基本設計": f"{prefix}-design"},
        "groups": {"画面を整理する": f"{prefix}-screens"},
        "stages": {"画面を整理する": [f"{prefix}-list", "基本設計"]},
    }
    path = directory / f"{prefix}-project.json"
    path.write_text(json.dumps(project))
    path.with_name(project["stagesFile"]).write_text(json.dumps(stages))
    return path


def pull(**overrides):
    return dict({"state": "OPEN", "baseRefName": "main", "isDraft": False,
                 "reviewDecision": None, "repository": {"nameWithOwner": sync.REPO},
                 "latestReviews": {"nodes": []}}, **overrides)


def issue(*prs, **overrides):
    return dict({"closed": False, "assignees": {"totalCount": 0},
                 "closedByPullRequestsReferences": {"nodes": list(prs)}}, **overrides)


class ProjectTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.project = write_project(self.directory)
        sync.configure(self.project)

    @patch.object(sync, "graphql", return_value={"repository": {}})
    def test_other_project_uses_its_own_repository_tasks_and_statuses(self, api):
        sync.configure(write_project(self.directory, "team/service", "second"))
        sync.repository(sync.ISSUE_QUERY, number=1)
        self.assertEqual(api.call_args.kwargs, {"owner": "team", "name": "service", "number": 1})
        sync.set_field("item", "タスク", "second-list")
        self.assertEqual(api.call_args.kwargs["project"], "second-project")
        self.assertEqual(api.call_args.kwargs["field"], "second-task")
        self.assertEqual(sync.FIELDS["成果物"], "second-group")
        self.assertEqual(sync.STATUSES["Done"], "second-4")
        self.assertEqual(sync.CONFIG["stages"]["画面を整理する"], ["second-list", "基本設計"])

    def test_configuration_is_checked_before_board_changes(self):
        with patch.dict(sync.CONFIG, groups={}):
            with self.assertRaises(ValueError):
                sync.validate_settings()
        with patch.dict(sync.STATUSES, {}, clear=True):
            with self.assertRaises(ValueError):
                sync.validate_settings()

    @patch.object(sync, "handle")
    def test_main_loads_caller_settings_and_event(self, handle):
        config = write_project(self.directory, "team/service", "second")
        event = {"action": "opened", "issue": {"number": 17}}
        path = self.directory / "event.json"
        path.write_text(json.dumps(event))
        with patch.dict(os.environ, GITHUB_REPOSITORY="team/service", ROADMAP_PROJECT=str(config),
                        GITHUB_EVENT_PATH=str(path)):
            sync.main()
        self.assertEqual(sync.REPO, "team/service")
        handle.assert_called_once_with(event)

    @patch.object(sync, "handle")
    def test_main_rejects_settings_from_another_repository(self, handle):
        config = write_project(self.directory, "team/service", "second")
        with patch.dict(os.environ, GITHUB_REPOSITORY="example/app", ROADMAP_PROJECT=str(config)):
            with self.assertRaises(RuntimeError):
                sync.main()
        handle.assert_not_called()

    @patch.object(sync, "sync")
    def test_status_notifications_never_write_to_projects(self, update):
        for name in ("Backlog", "Todo", "In progress", "In review", "Done"):
            sync.handle({"action": "status_changed", "issue": {"number": 7},
                         "status": {"name": name}})
        update.assert_not_called()

    def test_synced_board_supports_todo_and_preserves_reopen_destination(self):
        config = json.loads(self.project.read_text())
        config["statuses"]["first-1"] = "Todo"
        self.project.write_text(json.dumps(config))
        sync.configure(self.project)
        task = issue(assignees={"totalCount": 1})
        self.assertEqual(sync.status(task, {"action": "assigned"}, "Todo"), "In progress")
        for name in ("Backlog", "Todo", "In progress", "In review"):
            self.assertEqual(sync.status(task, {"action": "reopened"}, name), name)

    @patch.object(sync, "sync")
    def test_issue_edits_and_manual_refresh_leave_board_untouched(self, update):
        sync.handle({"action": "edited", "issue": {"number": 7}})
        sync.handle({"inputs": {}})
        update.assert_not_called()
        event = {"action": "opened", "issue": {"number": 7}}
        sync.handle(event)
        update.assert_called_once_with(7, event)

    @patch.object(sync, "closing_issues", return_value=[7, 8])
    @patch.object(sync, "sync")
    def test_pr_edits_still_update_linked_issues(self, update, closing):
        event = {"action": "edited", "pull_request": {"number": 9, "base": {"ref": "main"}}}
        sync.handle(event)
        closing.assert_called_once_with(9)
        self.assertEqual(update.call_args_list, [call(7, event), call(8, event)])

    def test_completed_is_final(self):
        self.assertEqual(sync.status(issue(pull(), closed=True, stateReason="COMPLETED"),
                                     {"action": "closed"}, "In review"), "Done")
        self.assertIsNone(sync.status(issue(closed=True, stateReason="NOT_PLANNED"),
                                      {"action": "closed"}, "Ready"))

    def test_manual_progress_survives_assignment(self):
        task = issue(assignees={"totalCount": 1})
        event = {"action": "assigned"}
        self.assertEqual(sync.status(task, event, "In review"), "In review")
        self.assertEqual(sync.status(task, event, "Ready"), "In progress")
        self.assertEqual(sync.status(issue(), {"action": "opened"}, None), "Backlog")
        self.assertEqual(sync.status(issue(), {"action": "reopened"}, "Done"), "In progress")

    def test_review(self):
        event = {"action": "submitted", "pull_request": {}}
        for pr in [pull(isDraft=True), pull(reviewDecision="CHANGES_REQUESTED"),
                   pull(latestReviews={"nodes": [{"state": "CHANGES_REQUESTED"}]})]:
            self.assertEqual(sync.status(issue(pr), event, "In review"), "In progress")
        for pr in [pull(), pull(reviewDecision="APPROVED")]:
            self.assertEqual(sync.status(issue(pr), event, "Ready"), "In review")

    def test_unmerged_pr_and_parallel_review(self):
        event = {"action": "closed", "pull_request": {"merged": False}}
        self.assertEqual(sync.status(issue(), event, "In review"), "In progress")
        self.assertEqual(sync.status(issue(pull()), event, "In review"), "In review")
        event["pull_request"]["merged"] = True
        self.assertIsNone(sync.status(issue(), event, "In review"))

    @patch.object(sync, "graphql")
    def test_skip_cross_repository_links(self, api):
        refs = {"nodes": [{"number": i, "repository": {"nameWithOwner": repo}}
                          for i, repo in enumerate(["other/repo", sync.REPO])],
                "pageInfo": {"hasNextPage": False}}
        api.return_value = {"repository": {"pullRequest": {"closingIssuesReferences": refs}}}
        self.assertEqual(list(sync.closing_issues(1)), [1])

    @patch.object(sync, "set_field")
    @patch.object(sync, "graphql")
    def test_issue_form(self, api, field):
        name, (task, phase) = next(iter(sync.CONFIG["stages"].items()))
        api.return_value = {"repository": {"milestones": {"nodes": [{"title": phase, "id": "m"}]}}}
        body = f"### タスク\r\n\r\n{name}\r\n\r\n### 完了条件\r\n\r\n確認する"
        sync.classify({"id": "i", "milestone": None}, "card", body)
        self.assertEqual(field.call_args_list, [
            call("card", "成果物", sync.CONFIG["groups"][name]),
            call("card", "工程", sync.CONFIG["phases"][phase]),
            call("card", "タスク", task),
        ])
        self.assertEqual(api.call_args.kwargs, {"id": "i", "milestone": "m"})

    @patch.object(sync, "set_field")
    @patch.object(sync, "graphql")
    def test_manual_milestone_is_preserved(self, api, field):
        name = next(iter(sync.CONFIG["stages"]))
        sync.classify({"id": "i", "milestone": {"id": "old"}}, "card", f"### タスク\n\n{name}")
        self.assertEqual(field.call_count, 3)
        api.assert_not_called()

    @patch.object(sync, "set_field")
    @patch.object(sync, "graphql")
    def test_no_task_for_non_task_and_unknown_forms(self, api, field):
        name = next(iter(sync.CONFIG["stages"]))
        for body in (None, "進行管理", f"### 成果物\n\n{name}", "### タスク\n\n未定"):
            sync.classify({"id": "i", "milestone": None}, "card", body)
        api.assert_not_called()
        field.assert_not_called()

    def test_fixing_a_form_repairs_only_missing_classification(self):
        body = "### タスク\n\n" + next(iter(sync.CONFIG["stages"]))
        record = issue(id="i", body="", projectItems={"nodes": []})
        event = {"action": "opened", "issue": {"number": 7}}
        with patch.object(sync, "repository", return_value={"issue": record}), \
                patch.object(sync, "add_item", return_value="id") as add, \
                patch.object(sync, "classify") as classify, patch.object(sync, "set_field") as update:
            sync.handle(event)
            add.assert_not_called()
            record["body"] = event["issue"]["body"] = body
            event["action"] = "edited"
            sync.handle(event)
            add.assert_called_once_with("i")
            classify.assert_called_once_with(record, "id", body)
            record["projectItems"]["nodes"] = [{"id": "id", "project": {"id": sync.PROJECT},
                                              "isArchived": False, "task": {"name": "手動"}}]
            sync.handle(event)
            self.assertEqual(classify.call_count, 1)
            update.assert_not_called()
