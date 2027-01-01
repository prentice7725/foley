import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from preferences import Preferences, Conflict, open_library


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.path = "UI\\버튼.wav"
        self.codes = {"ANMLCat", "UIBeep"}
        self.store = Preferences(self.base, [self.path], self.codes)

    def test_snapshot_browser_user_precedence(self):
        path = self.path
        snapshot = {"picks": {"id": {"tags": ["old"], "favorite": True, "ucs": "ANMLCat"}}}
        (self.base / "agent-picks.json").write_text(json.dumps(snapshot))

        def reopen():
            return open_library(self.base, [[path, 1]], self.codes, ["id"])

        store = reopen()
        self.assertEqual(store.read()[0][path]["tags"], ["old"])
        entries = {path: {"tags": ["browser"], "favorite": True, "review": {"ucs": "UIBeep"}}}
        store.migrate(entries)
        self.assertEqual(store.read()[0], entries)
        store.write(path, entries[path], dict(tags=None, review=None, favorite=None))
        fresh = reopen()
        fresh.migrate(entries)
        self.assertEqual(fresh.read()[0], {})
        self.assertEqual(json.loads((self.base / "agent-picks.json").read_bytes()), snapshot)

    def test_conflict_rolls_back_but_other_fields_can_change(self):
        path = self.path
        other = Preferences(self.base, [path], self.codes)
        self.store.write(path, {"tags": None}, {"tags": ["one"]})
        other.write(path, {"favorite": None}, {"favorite": True})
        with self.assertRaises(Conflict):
            other.write(
                path, {"review": None, "tags": None}, {"review": {"kept": ""}, "tags": ["two"]}
            )
        self.assertEqual(self.store.read()[0][path], {"favorite": True, "tags": ["one"]})

    def test_damaged_snapshot_does_not_block_db(self):
        old = self.base / "agent-picks.json"
        old.write_bytes(b"{")
        store = open_library(self.base, [[self.path, 1]], self.codes, ["id"])
        self.assertEqual(store.read()[0], {})
        self.assertEqual(old.read_bytes(), b"{")
        picks = {"id": {"tags": "broken", "ucs": [], "favorite": True}}
        old.write_text(json.dumps({"picks": picks}))
        store = open_library(self.base, [[self.path, 1]], self.codes, ["id"])
        self.assertEqual(store.read()[0], {self.path: {"favorite": True}})

    def test_scoped_validation(self):
        path = self.path
        for field, value in (
            ("review", {"ucs": "unknown"}),
            ("tags", "text"),
            ("path", "x"),
            ("favorite", 1),
        ):
            with self.assertRaises(ValueError):
                self.store.write(path, {field: None}, {field: value})
        with self.assertRaises(ValueError):
            self.store.write("../other", {"tags": None}, {"tags": ["oops"]})
        self.store.write(path, {"review": None}, {"review": {"kept": ""}})
        self.assertEqual(self.store.read()[0][path], {"review": {"kept": ""}})
        other = self.base / "other"
        other.mkdir()
        self.assertEqual(Preferences(other, [path], self.codes).read()[0], {})
