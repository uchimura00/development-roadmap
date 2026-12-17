import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.export import STAGES, export, validate


class SnapshotTests(TestCase):
    def test_only_aggregate_counts(self):
        data = {"updated": "2026-12-17T00:00:00+00:00", "counts": {"wire": {"Done": 2}}}
        self.assertEqual(validate(data), data)
        with self.assertRaises(ValueError):
            validate(dict(data, title="private"))
        for counts in [{}, {"other": {"Done": 1}}, {"wire": {"title": 1}}, {"wire": []},
                       {"wire": {"Ready": "private"}}, {"wire": {"Done": -1}}]:
            with self.assertRaises(ValueError):
                validate(dict(data, counts=counts))

    def test_revisions_are_only_order_numbers(self):
        data = {"updated": "2026-12-17T01:00:00+00:00", "counts": {"wire": {"Done": 1}}}
        validate(dict(data, revisions={"wire": 1, "choice": 0}))
        for invalid in ({"wire": True}, {"other": 1}, {"wire": -1},
                        {"wire": "sensitive"}, {"wire": len(STAGES) + 1}):
            with self.assertRaises(ValueError):
                validate(dict(data, revisions=invalid))


class ProjectTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.scripts = Path(directory.name) / "scripts"
        self.public = Path(directory.name) / "public"
        self.scripts.mkdir()
        self.public.mkdir()
        self.first = dict(id="example", name="Example", snapshot="snapshot.json",
                          board="https://github.com/users/example/projects/1", progress="progress.json")
        self.second = dict(id="sample-2", name="Sample", snapshot="snapshot-sample-2.json",
                           board="https://github.com/orgs/sample/projects/2", progress="progress-sample-2.json")
        self.data = dict(updated="2026-12-18T08:00:00+09:00", counts={"dev": {"Done": 3}})
        self.other = dict(self.data, counts={"dev": {"Ready": 2}, "existing": {"Backlog": 1}})
        (self.scripts / self.first["snapshot"]).write_text(json.dumps(self.data))
        (self.scripts / self.second["snapshot"]).write_text(json.dumps(self.other))

    def publish(self, *projects):
        (self.public / "projects.json").write_text(json.dumps(projects))
        export(self.scripts, self.public)

    def test_separate_projects_use_the_same_generic_task_ids(self):
        self.publish(self.first, self.second)
        self.assertEqual(json.loads((self.public / self.first["progress"]).read_text()), self.data)
        self.assertEqual(json.loads((self.public / self.second["progress"]).read_text()), self.other)

    def test_invalid_project_prevents_partial_export(self):
        (self.scripts / self.second["snapshot"]).write_text(json.dumps(dict(self.other, title="private")))
        with self.assertRaises(ValueError):
            self.publish(self.first, self.second)
        self.assertFalse((self.public / self.first["progress"]).exists())

    def test_no_collisions_or_unrelated_files(self):
        for key in ("id", "board", "snapshot", "progress"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.publish(self.first, {**self.second, key: self.first[key]})
        for fields in ({"id":"general"}, {"snapshot": "../snapshot.json"}, {"progress": "/progress.json"},
                       {"progress": "generic.json"}, {"progress": "projects.json"},
                       {"progress": "progress-../index.html"}, {"board": "javascript:alert(1)"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.publish(dict(self.first, **fields))
        self.assertFalse((self.public / self.first["progress"]).exists())

    def test_no_writes_through_symlinks(self):
        (self.public / self.first["progress"]).symlink_to(self.public / "generic.json")
        with self.assertRaises(ValueError):
            self.publish(self.first)
        self.assertFalse((self.public / "generic.json").exists())
