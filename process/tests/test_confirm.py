"""Check merge eligibility, task dependencies and writes without contacting GitHub."""
import base64
from copy import deepcopy
import json
import subprocess
import unittest
from unittest.mock import patch

from automation import confirm, validate


REPO = "example/app"
DATA = validate.load_process(validate.PROCESS_DIR)
PROJECT = {"project": "demo", "processVersion": DATA["version"], "documents": {},
           "applicability": {}, "repository": REPO, "id": "board", "fields": {"タスク": "tasks"}}
STATE = {"project": "demo", "processVersion": DATA["version"], "nodes": {
    "P01": {"state": "confirmed", "criteriaMet": True, "revision": "r1"},
    "P02": {"state": "draft"}}, "requirements": {"REQ-01": {}}}
ISSUE = {"number": 12, "state": "CLOSED", "stateReason": "COMPLETED",
         "repository": {"nameWithOwner": REPO}}
ITEM = {"type": "ISSUE", "isArchived": False, "gate": None, "content": ISSUE,
        "task": {"field": {"id": "tasks"},
                 "name": next(t["name"] for t in DATA["tasks"] if t["id"] == "P02")}}
REVIEW = {"state": "COMMENTED", "author": {"login": "reviewer"}, "commit": {"oid": "head"},
          "body": "完了条件確認済み P02 #12\n根拠を照合した。", "submittedAt": "01", "lastEditedAt": None}
PR = {"baseRefName": "main", "mergedAt": "02", "mergeCommit": {"oid": "merge"},
      "body": "成果物\nCloses #12\r\n", "lastEditedAt": None, "headRefOid": "head",
      "reviewDecision": None,
      "closingIssuesReferences": {"nodes": [ISSUE], "pageInfo": {"hasNextPage": False}},
      "reviews": {"nodes": [REVIEW], "pageInfo": {"hasNextPage": False}}}


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.pr = deepcopy(PR)
        self.review = self.pr["reviews"]["nodes"][0]
        self.write = self.enterContext(patch.object(confirm, "can_write", return_value=True))

    def targets(self):
        return confirm.reviewed(REPO, self.pr)

    def test_review_on_final_commit(self):
        for kind in ("COMMENTED", "APPROVED"):
            self.review["state"] = kind
            self.assertEqual(self.targets(), {("P02", 12)})
        self.write.return_value = False
        self.assertFalse(self.targets())

    def test_no_implicit_attestation(self):
        for change in ({"body": "LGTM"}, {"body": "> 完了条件確認済み P02 #12"},
                       {"body": "完了条件確認済み P02 #13"}, {"body": "完了条件確認済み G01 #12"},
                       {"state": "DISMISSED"}, {"state": "CHANGES_REQUESTED"},
                       {"submittedAt": "03"}, {"lastEditedAt": "03"}, {"commit": None},
                       {"commit": {"oid": "old"}}, {"author": None}):
            with self.subTest(change=change):
                self.review.update(REVIEW | change)
                self.assertFalse(self.targets())

    def test_later_review_withdraws_confirmation(self):
        self.pr["reviews"]["nodes"].append(REVIEW | {"state": "CHANGES_REQUESTED"})
        self.assertFalse(self.targets())

    def test_refs_and_incomplete_pr(self):
        for change in ({"body": "Refs #12"}, {"body": "Closes #121"}, {"mergedAt": None},
                       {"baseRefName": "other"}, {"lastEditedAt": "03"},
                       {"reviewDecision": "CHANGES_REQUESTED"}):
            self.pr.update(PR | change)
            self.assertFalse(self.targets())

    def test_only_completed_closing_issue_in_same_repository(self):
        for change in ({"repository": {"nameWithOwner": "other/app"}}, {"state": "OPEN"},
                       {"stateReason": "NOT_PLANNED"}, {"number": 21}):
            self.pr["closingIssuesReferences"]["nodes"] = [ISSUE | change]
            self.assertFalse(self.targets())
        self.pr["reviews"]["pageInfo"]["hasNextPage"] = True
        with self.assertRaises(ValueError):
            self.targets()

    def test_project_mapping(self):
        gate = ITEM | {"task": None, "gate": {"name": "gate"}}
        items = [ITEM, gate, ITEM | {"isArchived": True}, ITEM | {"type": "PULL_REQUEST"}]
        self.assertEqual(confirm.task_issues(DATA, PROJECT, items), {"P02": {12: True}})
        for change in ({"type": "REDACTED"}, {"gate": {"name": "gate"}}):
            with self.assertRaises(ValueError):
                confirm.task_issues(DATA, PROJECT, [ITEM | change])

    def test_missing_classification_is_scoped_to_its_own_task(self):
        unknown = ITEM | {"task": None, "content": ITEM["content"] | {"number": 99}}
        self.assertEqual(confirm.task_issues(DATA, PROJECT, [ITEM, unknown]), {"P02": {12: True}})
        unknown["content"]["body"] = "### タスク\n\n" + ITEM["task"]["name"]
        groups = confirm.task_issues(DATA, PROJECT, [ITEM, unknown])
        self.assertEqual(groups, {"P02": {12: True, 99: False}})

    def propose(self, state, groups=None, before=None):
        return confirm.proposed(DATA, PROJECT, state, before or state, "merge", self.targets(),
                                groups if groups is not None else {"P02": {12: True}})

    def test_criteria_only_after_prerequisites(self):
        state = deepcopy(STATE)
        state["nodes"]["P01"] = {"state": "draft"}
        self.assertEqual(self.propose(state), state)
        updated = self.propose(STATE)
        self.assertEqual(updated["nodes"]["P02"],
                         {"state": "confirmed", "criteriaMet": True, "revision": "merge"})
        self.assertEqual(updated["nodes"]["P01"], STATE["nodes"]["P01"])
        self.assertEqual(updated["requirements"], STATE["requirements"])
        self.assertEqual(self.propose(updated, before=STATE), updated)

    def test_per_requirement_or_changed_decision_is_preserved(self):
        state = deepcopy(STATE)
        state["nodes"]["P02"]["revision"] = "newer"
        self.assertEqual(self.propose(state, before=STATE), state)
        state["requirements"]["REQ-01"]["nodes"] = {"P02": {"state": "draft"}}
        self.assertEqual(self.propose(state), state)

    def test_open_sibling_wrong_task_and_unmapped_issue(self):
        for groups in ({}, {"P01": {12: True}}, {"P02": {13: True}}, {"P02": {12: True, 13: False}}):
            self.assertEqual(self.propose(STATE, groups), STATE)

    def test_multiple_closures_in_dependency_order(self):
        updated = confirm.proposed(DATA, PROJECT, STATE | {"nodes": {}}, {"nodes": {}}, "merge",
                                   {("P01", 11), ("P02", 12)}, {"P01": {11: True}, "P02": {12: True}})
        self.assertEqual([updated["nodes"][k]["state"] for k in ("P01", "P02")],
                         ["confirmed", "confirmed"])

    def test_single_file_commit_is_bound_to_the_read_revision(self):
        with patch.object(confirm, "graphql") as call:
            call.return_value = {"createCommitOnBranch": {"commit": {"oid": "result"}}}
            self.assertEqual(confirm.commit(REPO, "base", 15, STATE, ["P02"]), "result")
            request = call.call_args.kwargs["input"]
        self.assertEqual(request["expectedHeadOid"], "base")
        self.assertEqual(request["branch"], {"repositoryNameWithOwner": REPO, "branchName": "main"})
        addition, = request["fileChanges"]["additions"]
        self.assertEqual(addition["path"], ".github/roadmap/state.json")
        self.assertEqual(json.loads(base64.b64decode(addition["contents"])), STATE)

    def test_preflight_without_pr_never_writes(self):
        with patch.object(confirm, "check_project") as check, patch.object(confirm, "commit") as commit:
            check.return_value = None
            self.assertIsNone(confirm.run(REPO, None))
            check.assert_called_once()
            with self.assertRaises(ValueError):
                confirm.run(REPO, None, True)
            commit.assert_not_called()

    def test_dry_run_and_racing_merge(self):
        self.enterContext(patch.object(confirm, "repository", return_value={"pullRequest": PR}))
        self.enterContext(patch.object(confirm, "board_items", return_value=[ITEM]))
        read = self.enterContext(patch.object(confirm, "snapshot"))
        commit = self.enterContext(patch.object(confirm, "commit"))
        read.return_value = ("base", PROJECT, STATE, STATE)
        self.assertIsNone(confirm.run(REPO, 15))
        commit.assert_not_called()
        newer = STATE | {"requirements": {"REQ-02": {}}}
        read.side_effect = [read.return_value, ("new", PROJECT, newer, STATE),
                            ("new", PROJECT, newer, STATE)]
        commit.side_effect = [subprocess.CalledProcessError(1, "gh"), "result"]
        with patch.object(confirm.time, "sleep"):
            self.assertEqual(confirm.run(REPO, 15, apply=True), "result")
        self.assertEqual(commit.call_count, 2)
        self.assertEqual(commit.call_args.args[1], "new")
        self.assertEqual(commit.call_args.args[3]["requirements"], newer["requirements"])
