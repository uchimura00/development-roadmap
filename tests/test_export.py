from unittest import TestCase
from scripts.export import validate


class SnapshotTests(TestCase):
    def test_only_aggregate_counts(self):
        data = {"updated": "2026-12-17T00:00:00+00:00", "counts": {"wire": {"Done": 2}}}
        self.assertEqual(validate(data), data)
        with self.assertRaises(ValueError):
            validate(dict(data, title="private"))
        for counts in [{}, {"other": {"Done": 1}}, {"wire": {"title": 1}},
                       {"wire": {"Ready": "private"}}, {"wire": {"Done": -1}}]:
            with self.assertRaises(ValueError):
                validate(dict(data, counts=counts))
