import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from preferences import Preferences, Conflict, Unavailable, open_library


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

    def snapshot(self):
        picks = {"id": {"tags": ["old"], "favorite": True, "ucs": "ANMLCat"}}
        (self.base / "agent-picks.json").write_text(json.dumps({"picks": picks}))
        return open_library(self.base, [[self.path, 1]], self.codes, ["id"])

    def test_values_removed_in_browser_are_not_restored(self):
        store = self.snapshot()
        store.migrate({}, complete=["tags", "favorite"])
        expected = {self.path: {"review": {"ucs": "ANMLCat"}}}
        self.assertEqual(store.read()[0], expected)
        self.assertEqual(self.snapshot().read()[0], expected)
        # A different browser profile may still hold the value.
        store.migrate({self.path: {"tags": ["other"]}}, complete=["tags"])
        self.assertEqual(store.read()[0][self.path]["tags"], ["other"])

    def test_missing_browser_record_keeps_snapshot(self):
        store = self.snapshot()
        before = store.read()[0]
        store.migrate({})
        self.assertEqual(store.read()[0], before)
        store.write(self.path, {"tags": ["old"]}, {"tags": ["mine"]})
        store.migrate({}, complete=["tags"])
        self.assertEqual(store.read()[0][self.path]["tags"], ["mine"])
        for complete in ("tags", ["path"], [[]], {}):
            with self.assertRaises((ValueError, TypeError)):
                store.migrate({}, complete=complete)

    def test_broken_unicode_is_rejected(self):
        with self.assertRaises(ValueError):
            self.store.write(self.path, {"tags": None}, {"tags": ["\ud83d"]})
        self.assertEqual(self.store.read()[0], {})
        self.store.write(self.path, {"tags": None}, {"tags": ["\U0001f600"]})
        self.assertEqual(self.store.read()[0][self.path]["tags"], ["\U0001f600"])

    def test_damaged_db_is_reported_and_preserved(self):
        file = self.base / "preferences.sqlite"
        file.write_bytes(b"garbage" * 1000)
        with self.assertRaisesRegex(Unavailable, "damaged.*preferences.sqlite"):
            Preferences(self.base, [self.path], self.codes)
        self.assertEqual(file.read_bytes(), b"garbage" * 1000)

    def test_locked_db_is_not_reported_as_damaged(self):
        error = sqlite3.OperationalError("database is locked")
        with patch.object(Preferences, "connect", side_effect=error):
            with self.assertRaisesRegex(Unavailable, "Cannot open"):
                Preferences(self.base, [self.path], self.codes)

    def test_cli_outputs_broken_unicode_as_json(self):
        """A record saved by the previous version must stay readable and removable."""
        repo = Path(__file__).resolve().parents[1]
        folder = self.base / "audio"
        folder.mkdir()
        (folder / "a.mp3").write_bytes(b"x")
        env = dict(os.environ, FOLEY_HOME=str(self.base / "home"))

        def run(script, *args):
            return subprocess.run(
                [sys.executable, str(repo / script), *args], env=env, capture_output=True
            )

        run("foley.py", str(folder), "--basic", "--index-only").check_returncode()
        index = next((self.base / "home").glob("libraries/*/index.json"))
        store = Preferences(index.parent, ["a.mp3"], self.codes)
        store.write("a.mp3", {"tags": None}, {"tags": ["x"]})
        with closing(store.connect()) as db, db:
            db.execute("UPDATE edits SET value=?", (json.dumps(["\ud83d"]),))
        result = run("sfx.py", "--folder", str(folder), "search")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["results"][0]["tags"], ["\ud83d"])
        store.write("a.mp3", {"tags": ["\ud83d"]}, {"tags": None})
        self.assertEqual(store.read()[0], {})

    def test_collect_many(self):
        other = "UI\\other.wav"
        store = Preferences(self.base, [self.path, other], self.codes)
        store.edit_collection("create", name="숲", paths=[self.path, other])
        group = store.collections()[0]
        self.assertEqual(group["paths"], [self.path, other])
        store.edit_collection("create", name="호수", paths=[other])
        store.edit_collection("add", store.collections()[1]["id"], paths=[other, self.path])
        self.assertEqual(store.collections()[1]["paths"], [other, self.path])
        # 하나라도 잘못되면 컬렉션을 만들지 않는다.
        for paths in ([], [self.path, "없는 파일"], "문자열", [1]):
            with self.subTest(paths), self.assertRaises(ValueError):
                store.edit_collection("create", name="실패", paths=paths)
        with self.assertRaises(ValueError):
            store.edit_collection("remove", group["id"], paths=[self.path])
        self.assertEqual(len(store.collections()), 2)

    def test_collections(self):
        other = "UI\\other.wav"
        store = Preferences(self.base, [self.path, other], self.codes)
        store.edit_collection("create", name=" 보스전 ", path=self.path)
        boss = store.collections()[0]
        self.assertEqual((boss["name"], boss["paths"]), ("보스전", [self.path]))
        for _ in range(2):
            store.edit_collection("add", boss["id"], path=other)
        self.assertEqual(store.collections()[0]["paths"], [self.path, other])
        # 색인에서 잠시 사라진 파일의 기록은 남는다.
        self.assertEqual(
            Preferences(self.base, [other], self.codes).collections()[0]["paths"], [other]
        )
        self.assertEqual(store.collections()[0]["paths"], [self.path, other])
        store.edit_collection("remove", boss["id"], path=self.path)
        store.edit_collection("create", name="Forest")
        with self.assertRaises(Conflict):
            store.edit_collection("create", name="forest")
        with self.assertRaises(Conflict):
            store.edit_collection("rename", boss["id"], name="FOREST")
        store.edit_collection("rename", boss["id"], name="최종 보스")
        self.assertEqual([c["name"] for c in store.collections()], ["최종 보스", "Forest"])
        last = store.collections()[1]["id"]
        store.edit_collection("delete", last)
        with self.assertRaises(Conflict):
            store.edit_collection("add", last, path=other)
        store.edit_collection("create", name="Forest")
        self.assertNotEqual(store.collections()[1]["id"], last)
        self.assertEqual(store.read(), ({}, None))
        for args in (
            ("create", None, ""),
            ("create", None, "a\nb"),
            ("create", None, "\ud83d"),
            ("create", None, "x" * 61),
            ("create", None, "ok", "../x"),
            ("add", boss["id"], None, None),
            ("add", True, None, other),
            ("drop", boss["id"]),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                store.edit_collection(*args)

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
