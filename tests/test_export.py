import json
from unittest import TestCase
from unittest.mock import patch
from scripts.export import counts, pages, DELIVERABLES, STATUS


def card(stage="wire", status="Done", archived=False):
    return dict(isArchived=archived, content="PRIVATE", stage={
        "optionId": next(k for k, v in DELIVERABLES.items() if v == stage)
    }, status={"optionId": next(k for k, v in STATUS.items() if v == status)})


class ExportTest(TestCase):
    def test_only_aggregate_counts(self):
        cards = [card(), card(), card(status="Ready"), card(archived=True),
                 dict(card(), stage=None), dict(card(), stage={"optionId": "other"})]
        self.assertEqual(counts(cards), {"wire": {"Done": 2, "Ready": 1}})

    def test_unset_status_is_not_done(self):
        self.assertEqual(counts([dict(card(), status=None)]), {"wire": {"Unknown": 1}})

    def test_empty_export_stops_publication(self):
        with self.assertRaises(RuntimeError):
            counts([])

    @patch("scripts.export.subprocess.check_output")
    def test_pagination(self, mock):
        def page(more):
            return json.dumps({"data": {"user": {"projectV2": {
                "id": "PVT_kwHODLJurs4BsGuE", "items": {"nodes": [card()],
                "pageInfo": {"hasNextPage": more, "endCursor": "cursor"}}
            }}}})
        mock.side_effect = [page(True), page(False)]
        self.assertEqual(counts(pages()), {"wire": {"Done": 2}})
        self.assertIn("after=cursor", mock.call_args.args[0])
