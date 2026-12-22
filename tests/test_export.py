import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from unittest.mock import patch
from datetime import datetime
from scripts.export import STAGES, TASKS, STATUSES, export, validate
from scripts.projects import add_merge_times, aggregate, items


class SnapshotTests(TestCase):
    def test_only_aggregate_counts(self):
        data = {"updated": "2026-12-17T00:00:00+00:00", "counts": {"B12": {"Done": 2}}}
        self.assertEqual(validate(data), data)
        with self.assertRaises(ValueError):
            validate(dict(data, title="private"))
        for counts in [{}, {"other": {"Done": 1}}, {"B12": {"title": 1}}, {"B12": []},
                       {"B12": {"Ready": "private"}}, {"B12": {"Done": -1}}]:
            with self.assertRaises(ValueError):
                validate(dict(data, counts=counts))

    def test_revisions_are_only_order_numbers(self):
        data = {"updated": "2026-12-17T01:00:00+00:00", "counts": {"B12": {"Done": 1}}}
        validate(dict(data, revisions={"B12": 1, "B03": 0}))
        for invalid in ({"B12": True}, {"other": 1}, {"B12": -1},
                        {"B12": "sensitive"}, {"B12": len(STAGES) + 1}):
            with self.assertRaises(ValueError):
                validate(dict(data, revisions=invalid))


def card(task="I02", status="Done", **changes):
    name = next(name for name, key in TASKS.items() if key == task)
    return dict({"type": "ISSUE", "task": {"name": name}, "isArchived": False,
                 "status": {"name": status}}, **changes)


class ProjectTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.public = Path(directory.name)
        self.first = dict(id="example", name="Example",
                          board="https://github.com/users/example/projects/1", progress="progress.json")
        self.second = dict(id="sample-2", name="Sample",
                           board="https://github.com/orgs/sample/projects/2", progress="progress-sample.json")

    def publish(self, *projects):
        (self.public / "projects.json").write_text(json.dumps(projects))
        export(self.public)

    @patch("scripts.export.items")
    def test_todo_and_legacy_ready_share_one_display_status(self, read):
        read.return_value = [card(status="Todo"), card(status="Ready")]
        self.publish(self.first)
        data = json.loads((self.public / self.first["progress"]).read_text())
        self.assertEqual(data["counts"], {"I02": {"Ready": 2}})

    @patch("scripts.export.items")
    def test_separate_projects_use_the_same_generic_task_ids(self, read):
        read.side_effect = [[card()] * 3, [card(status="Ready")] * 2]
        self.publish(self.first, self.second)
        for project, expected in [(self.first, {"Done": 3}), (self.second, {"Ready": 2})]:
            data = json.loads((self.public / project["progress"]).read_text())
            self.assertEqual(data["counts"], {"I02": expected})

    @patch("scripts.export.items")
    def test_inaccessible_project_is_isolated_and_does_not_leak_stale_data(self, read):
        for invalid in [[], [None], [card(type="REDACTED")], [dict(card(), task={"name":"unknown"})]]:
            read.side_effect = [invalid, [card()]]
            (self.public / self.first["progress"]).write_text("old data")
            self.publish(self.first, self.second)
            self.assertEqual(json.loads((self.public / self.first["progress"]).read_text()), {"unavailable": True})
            self.assertEqual(json.loads((self.public / self.second["progress"]).read_text())["counts"],
                             {"I02": {"Done": 1}})

    @patch("scripts.export.items")
    def test_no_valid_snapshots_stops_deployment(self, read):
        read.side_effect = [RuntimeError("private failure"), []]
        with self.assertRaisesRegex(RuntimeError, "No project"):
            self.publish(self.first, self.second)
        self.assertFalse((self.public / self.first["progress"]).exists())

    @patch("scripts.export.items")
    def test_no_collisions_or_unrelated_files(self, read):
        for key in ("id", "board", "progress"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.publish(self.first, {**self.second, key: self.first[key]})
        for fields in ({"id":"general"}, {"baseline": "2026-01-01"}, {"progress": "/progress.json"},
                       {"progress": "generic.json"}, {"progress": "progress-../index.html"},
                       {"board": "javascript:alert(1)"}):
            with self.assertRaises(ValueError):
                self.publish({**self.first, **fields})
        (self.public / self.first["progress"]).symlink_to(self.public / "generic.json")
        with self.assertRaises(ValueError):
            self.publish(self.first)
        read.assert_not_called()

    def test_gate_is_counted_once_and_ambiguous_cards_fail(self):
        gate = card("G01")["task"]
        records = [dict(card(), task=None, gate=gate), card("I02")]
        totals = aggregate(records, TASKS, STATUSES)
        self.assertEqual(totals["counts"], {"G01": {"Done": 1}, "I02": {"Done": 1}})
        for invalid in [dict(card(), gate=gate), card("G01"), dict(card(), task=None, gate=card()["task"])]:
            with self.assertRaises(ValueError):
                aggregate([invalid], TASKS, STATUSES)

    def test_only_aggregate_counts_and_relative_order(self):
        before = "2026-12-10T00:00:00Z"
        after = "2026-12-11T00:00:00Z"
        cards = [card(isArchived=True), dict(card(), task=None), card(content={"lastEditedAt": before}),
                 card("R05", content={"closedAt": after, "body":"PRIVATE"}),
                 card("R05", status="Ready"), card("B12", status="other"),
                 dict(card("B10"), status=None), dict(card("R07"), status={"name":"Done", "updatedAt": after})]
        data = aggregate(cards, TASKS, STATUSES, datetime.fromisoformat("2026-12-10T12:00:00+00:00"))
        self.assertEqual(data["counts"], {"I02":{"Done":1}, "R05":{"Ready":1,"Done":1},
                                           "B12":{"Unknown":1}, "B10":{"Unknown":1}, "R07":{"Done":1}})
        self.assertEqual(data["revisions"], dict(dict.fromkeys(STAGES, 0), R05=1, R07=1))
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertNotIn(after, json.dumps(data))
        self.assertEqual(aggregate(cards, TASKS, STATUSES)["revisions"]["R05"], 2)

    @patch("scripts.projects.subprocess.run")
    def test_pagination_and_query_scope(self, read):
        def page(more):
            from subprocess import CompletedProcess
            result = {"nodes": [card()], "pageInfo": {"hasNextPage": more, "endCursor": "next"}}
            data = {"data": {"owner": {"projectV2": {"items": result}}}}
            return CompletedProcess([], 0, stdout=json.dumps(data))
        for project, kind in [(self.first, "user"), (self.second, "organization")]:
            read.side_effect = [page(True), page(False)]
            self.assertEqual(len(list(items(project["board"]))), 2)
            args = read.call_args.args[0]
            self.assertIn("after=next", args)
            self.assertIn("owner: " + kind + "(", " ".join(args))
            self.assertNotIn("title", " ".join(args))
            self.assertNotIn("body", " ".join(args))
        read.side_effect = [page(True), page(True)]
        with self.assertRaisesRegex(RuntimeError, "cursor"):
            list(items(self.first["board"]))


class MergedPullTests(TestCase):
    early = "2026-12-10T00:00:00Z"
    late = "2026-12-11T00:00:00Z"

    def page(self, nodes, cursor=None):
        return {"nodes": nodes, "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor}}

    def pull(self, key="p", branch="main", repo="r", merged=True):
        return {"id": key, "repository": {"id": repo}, "baseRefName": branch,
                "mergedAt": self.late if merged else None}

    def issue(self, number=7, closing=(), mentions=()):
        return {"id": str(number), "number": number, "closedAt": self.early,
                "repository": {"id": "r", "defaultBranchRef": {"name": "main"}},
                "closing": self.page(closing),
                "mentions": self.page([{"source": pr} for pr in mentions])}

    @patch("scripts.projects.graphql")
    def test_refs_only_affect_explicit_targets_and_keep_pr_text_private(self, query):
        pr = self.pull()
        cards = [card("R05", content=self.issue(7, mentions=[pr])),
                 card("I02", content=self.issue(70, mentions=[pr])),
                 card("B12", "In progress", content=self.issue(9, mentions=[pr]))]
        query.return_value = {"nodes": [{"id": "p", "body": "PRIVATE #70\r\nRefs #7, #9\r\n"}]}
        add_merge_times(cards)
        query.assert_called_once()
        self.assertEqual(query.call_args.kwargs["ids"], ["p"])
        data = aggregate(cards, TASKS, STATUSES)
        self.assertEqual(data["revisions"], dict(dict.fromkeys(STAGES, 0), I02=1, R05=2, B12=2))
        self.assertEqual(data["counts"]["B12"], {"In progress": 1})
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertNotIn(self.late, json.dumps(data))

    @patch("scripts.projects.graphql")
    def test_closing_merge_ignores_duplicates_other_bases_repos_and_unmerged(self, query):
        pr = self.pull()
        ignored = [self.pull(branch="feature"), self.pull(repo="other"), self.pull(merged=False)]
        cards = [card("I02", content=self.issue(closing=[pr], mentions=[pr])),
                 card("R05", content=self.issue(closing=ignored, mentions=ignored + [{}])),
                 card("B12", content=self.issue(mentions=[pr]), isArchived=True)]
        add_merge_times(cards)
        query.assert_not_called()
        self.assertEqual(cards[0]["content"]["merges"], [self.late])
        self.assertEqual(aggregate(cards, TASKS, STATUSES)["revisions"]["R05"], 1)
        cards[1]["content"]["lastEditedAt"] = "2026-12-12T00:00:00Z"
        self.assertEqual(aggregate(cards, TASKS, STATUSES)["revisions"]["R05"], 2)

    @patch("scripts.projects.graphql")
    def test_ref_pagination_and_no_silent_loss_of_history(self, query):
        issue = self.issue()
        issue["mentions"] = self.page([], "next")
        query.side_effect = [{"node": {"page": self.page([{"source": self.pull()}])}},
                             {"nodes": [{"id": "p", "body": "Refs #7"}]}]
        add_merge_times([card(content=issue)])
        self.assertEqual(issue["merges"], [self.late])
        self.assertEqual(query.call_args_list[0].kwargs, {"id": "7", "cursor": "next"})
        query.side_effect = [{"node": {"page": issue["mentions"]}}]
        with self.assertRaisesRegex(RuntimeError, "cursor"):
            add_merge_times([card(content=issue)])
