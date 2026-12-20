import json
from unittest import TestCase
from unittest.mock import patch

from scripts import assessment
from scripts.projects import add_merge_times


def row():
    warning = {"code": "draft", "source": "P01", "message": "PRIVATE", "requirement": "PRIVATE"}
    return {"canStart": False, "canFinalize": False, "confirmed": False, "draftAvailable": False,
            "startBlockers": [warning, dict(warning, requirement="PRIVATE2")],
            "finalizeBlockers": [warning, dict(warning, code="criteria", source="P02")],
            "applicability": "applicable", "applicabilityReason": "PRIVATE", "conditions": ["PRIVATE"]}


class AssessmentTests(TestCase):
    def setUp(self):
        self.profile = {"repository": "owner/repo", "documents": ["docs/plan.md"], "id": "demo"}
        self.config = {"project": "demo", "repository": "owner/repo",
                       "documents": {"DOC-01": "docs/plan.md", "DOC-02": "docs/PRIVATE.md"}}

    def test_blockers_deduplicate_all_requirements_and_omit_text(self):
        summary = assessment.summarize(row())
        self.assertEqual(summary["startBlockers"], [["P01", "draft"]])
        self.assertEqual(summary["finalizeBlockers"], [["P02", "criteria"]])
        self.assertNotIn("PRIVATE", json.dumps(summary))

    def test_reject_unexpected_private_fields_and_invalid_links(self):
        snapshot = {"assessments": {"P02": assessment.summarize(row()), "P01": assessment.summarize(row())},
                    "issues": {"P02": [{"number": 10, "pulls": [20]}]}, "documents": {"DOC-01": "docs/plan.md"}}
        def check(data):
            assessment.check_details(data, self.profile, {"P02", "P01"}, {"DOC-01"})
        check(snapshot)
        for issue in ({"number": 10, "pulls": [20], "title": "PRIVATE"}, {"number": True, "pulls": []},
                      {"number": 10, "pulls": ["PRIVATE"]}):
            with self.assertRaises(ValueError):
                check(dict(snapshot, issues={"P02": [issue]}))
        with self.assertRaises(ValueError):
            check(dict(snapshot, documents={"DOC-01": "docs/PRIVATE.md"}))
        for fields in ({"body": "PRIVATE"}, {"startBlockers": [["P01", "PRIVATE"]]},
                       {"confirmed": "PRIVATE"}, {"finalizeBlockers": [["PRIVATE", "draft"]]}):
            with self.assertRaises(ValueError):
                check(dict(snapshot, assessments={**snapshot["assessments"],
                      "P02": dict(assessment.summarize(row()), **fields)}))

    def test_invalid_profile(self):
        assessment.check_profile(self.profile)
        for data in [{"repository": "../owner"}, {"documents": ["not-approved"]},
                     {"repository": "owner/repo", "documents": ["../bad"]}]:
            with self.assertRaises(ValueError):
                assessment.check_profile(data)

    @patch("scripts.assessment.read_project")
    def test_wrong_repository_is_not_evaluated(self, read):
        read.return_value = (dict(self.config, repository="x/wrong"), {}, set())
        with self.assertRaises(ValueError):
            assessment.detail_snapshot(self.profile, [], {})

    @patch("scripts.assessment.read_project")
    @patch("scripts.assessment.evaluate_records")
    def test_approved_links_only(self, evaluate, read):
        evaluate.return_value = {"P02": row()}
        read.return_value = (self.config, {}, {"docs/plan.md", "docs/PRIVATE.md"})
        def card(repo, number):
            issue = {"number": number, "repository": {"nameWithOwner": repo},
                     "pulls": {22, 21}, "title": "PRIVATE"}
            return {"content": issue, "isArchived": False, "type": "ISSUE", "task": {"name": "plan"}}
        cards = [card("owner/repo", 11), card("owner/other", 12), card("owner/repo", 10),
                 dict(card("owner/repo", 13), isArchived=True)]
        result = assessment.detail_snapshot(self.profile, cards, {"plan": "P02"})
        self.assertEqual(result["issues"]["P02"], [{"number": i, "pulls": [21, 22]} for i in [10, 11]])
        self.assertEqual(result["documents"], {"DOC-01": "docs/plan.md"})
        self.assertNotIn("PRIVATE", json.dumps(result))
        read.return_value = (self.config, {}, set())
        self.assertFalse(assessment.detail_snapshot(self.profile, [], {})["documents"])

    @patch("scripts.projects.graphql")
    def test_open_pr_is_linked_but_does_not_advance_revision(self, graphql):
        graphql.return_value = {"nodes": [{"id": "refs", "body": "Refs #5"}, {"id": "other", "body": "#5"}]}
        def page(nodes):
            return {"nodes": nodes, "pageInfo": {"hasNextPage": False}}
        def pr(key, number):
            return {"id": key, "number": number, "baseRefName": "main", "state": "OPEN",
                    "repository": {"id": "r"}, "mergedAt": None}
        issue = {"number": 5, "repository": {"id": "r", "defaultBranchRef": {"name": "main"}},
                 "closing": page([pr("close", 20)]),
                 "mentions": page([{"source": pr("refs", 21)}, {"source": pr("other", 22)}])}
        add_merge_times([{"type": "ISSUE", "isArchived": False, "task": {"name": "plan"}, "content": issue}])
        self.assertEqual(issue["pulls"], {20, 21})
        self.assertEqual(issue["merges"], [])
