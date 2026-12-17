from pathlib import Path
import json
from unittest import TestCase

from scripts.export import validate


class DependencyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        model = json.loads(Path("public/map.json").read_text())
        cls.nodes = {node["id"]: node for node in model["nodes"]}
        cls.rows = model["rows"]
        cls.arrows = model["arrows"]

    def test_every_output_in_one_phase_in_reading_order(self):
        flat = [key for group in self.rows for row in group for key in row]
        self.assertCountEqual(flat, self.nodes.keys())
        for phase, group in enumerate(self.rows):
            for row in group:
                for key in row:
                    node = self.nodes[key]
                    self.assertEqual(phase, node["p"])
                    self.assertFalse(set(node["kinds"]) - set(node["refs"]))
                    for source, reason in node["refs"].items():
                        self.assertTrue(reason.strip())
                        kind = node["kinds"].get(source, "base")
                        if kind == "mutual":
                            self.assertEqual(self.nodes[source]["kinds"][key], "mutual")
                            self.assertEqual(self.nodes[source]["p"], phase)
                        else:
                            self.assertIn(kind, ["base", "conditional", "decision"])
                            self.assertLess(flat.index(source), flat.index(key), (source, key))

    def test_arrows_are_real_and_all_outputs_reach_submission(self):
        for source, target in self.arrows:
            self.assertIn(source, self.nodes[target]["refs"])
        seen = set()
        queue = ["ship"]
        while queue:
            target = queue.pop()
            seen.add(target)
            node = self.nodes[target]
            queue.extend(k for k in node["refs"] if k not in seen and node["kinds"].get(k) != "mutual")
        self.assertEqual(seen, set(self.nodes))

    def test_decisions_and_tests_have_evidence(self):
        for target, sources in {
            "existing": {"limits","external"}, "poc": {"limits","quality","fn"},
            "choice": {"existing","poc","data"}, "accept": {"external","data"},
            "spec": {"if"}, "screens": {"state"}, "nav": {"state"},
            "dev": {"auth","handler","monitor"}, "test": {"monitor","cases","poc"}
        }.items():
            self.assertTrue(sources.issubset(self.nodes[target]["refs"]), target)

    def test_revisions_are_only_order_numbers(self):
        snapshot = {"updated":"2026-12-17T01:00:00+00:00", "counts":{"wire":{"Done":1}}}
        validate(dict(snapshot, revisions={"wire":1, "choice":0}))
        for invalid in ({"wire":True},{"other":1},{"wire":-1},{"wire":"sensitive"},{"wire":47}):
            with self.assertRaises(ValueError):
                validate(dict(snapshot, revisions=invalid))
