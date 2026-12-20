import json
from unittest import TestCase
from unittest.mock import patch

from scripts import impact


def item(n, name, edited=None):
    return {"type": "ISSUE", "isArchived": False, "task": {"name": name}, "status": {"updatedAt": None},
            "content": {"number": n, "lastEditedAt": edited, "comments": {"totalCount": int(n == 2)},
                        "repository": {"nameWithOwner": "org/test"}}}


class ImpactTests(TestCase):
    def setUp(self):
        self.profile = {"id": "trial", "repository": "org/test"}
        self.tasks = {"one": "P01", "two": "P02", "three": "M01"}
        self.cards = [item(1, "one", "v1"), item(2, "two")]
        self.version = impact.versions(self.profile, self.cards, self.tasks)["P01"]
        self.body = f"roadmap-impact P01 P02 {self.version} 影響なし\nPRIVATE"
        self.comment = {"id": 1, "body": self.body, "user": {"login": "writer"}}

    def read(self, *entries):
        with patch("scripts.impact.comments", return_value=entries), patch(
                "scripts.impact.writable", side_effect=lambda repo, user: user == "writer"):
            return impact.snapshot(self.profile, self.cards, self.tasks)

    def test_latest_authorized_decision_with_reason_on_matching_issue_only(self):
        blocked = dict(self.comment, id=4, body=self.body.replace("影響なし", "要修正"))
        data = self.read(blocked, self.comment, dict(self.comment, id=5, user={"login": "reader"}),
                         dict(self.comment, id=6, body=self.body.splitlines()[0]),
                         dict(self.comment, id=7, body=self.body.replace("P02", "M01")))
        self.assertEqual(data["impacts"], {"P02": {"P01": {"result": "action", "issue": 2}}})
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertNotIn("writer", json.dumps(data))
        data["issues"] = {"P02": [{"number": 2}]}
        impact.check(data, set(self.tasks.values()))
        data["impacts"]["P02"]["P01"]["reason"] = "PRIVATE"
        with self.assertRaises(ValueError):
            impact.check(data, set(self.tasks.values()))

    def test_source_change_invalidates_decision_but_other_updates_do_not(self):
        self.cards.append(item(3, "three", "v2"))
        self.assertEqual(self.read(self.comment)["impacts"]["P02"]["P01"]["result"], "unaffected")
        self.cards[0]["content"]["merges"] = ["v3"]
        self.assertEqual(self.read(self.comment)["impacts"], {})
        self.cards[0]["content"]["merges"] = []
        self.cards.append(item(4, "one"))
        self.assertEqual(self.read(self.comment)["impacts"], {})

    def test_does_not_mix_projects_or_accept_invalid_identity(self):
        self.profile["id"] = "other"
        self.assertEqual(self.read(self.comment)["impacts"], {})
        self.assertFalse(impact.writable("org/test", "../invalid"))
