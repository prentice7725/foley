"""Verify the assistant workflow with standalone Python and synthetic audio."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave
from test_portable import fixture, REPO


class Agent(unittest.TestCase):
    def test_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "sounds"
            fixture(root)
            env = dict(os.environ, FOLEY_HOME=str(Path(temp) / "cache"))

            def call(*args, success=True):
                result = subprocess.run(
                    [sys.executable, "-S", str(REPO / "sfx.py"), *map(str, args)],
                    cwd=temp,
                    env=env,
                    capture_output=True,
                )
                self.assertEqual(result.returncode == 0, success, result.stdout)
                return json.loads(result.stdout)

            subprocess.run(
                [
                    sys.executable,
                    "-S",
                    str(REPO / "foley.py"),
                    str(root),
                    "--basic",
                    "--index-only",
                ],
                env=env,
                check=True,
            )
            self.assertEqual(call("status")["files"], 6)
            cat = call("search", "고양이", "--ucs", "ANMLCat", "--max-seconds", 1)["results"][0]
            ident = cat["id"]
            sys.path.insert(0, str(REPO / "app"))
            from preferences import Preferences

            database = next((Path(temp) / "cache").glob("libraries/*/preferences.sqlite"))
            Preferences(database.parent, [cat["path"]], []).edit_collection(
                "create", name="보스전", path=cat["path"]
            )
            self.assertEqual(call("collections")["collections"], [{"name": "보스전", "files": 1}])
            found = call("search", "--collection", "보스전")["results"]
            self.assertEqual([x["id"] for x in found], [ident])
            self.assertEqual(found[0]["collections"], ["보스전"])
            call("search", "--collection", "없음", success=False)
            src = Path(call("inspect", ident)["source"])
            clip = Path(temp) / "미리 듣기.wav"
            call("preview", ident, "--start", 0.1, "--seconds", 0.2, "--out", clip)
            with wave.open(str(clip)) as f:
                self.assertEqual(f.getnframes(), 3200)
            dst = Path(temp) / "game" / "cat.wav"
            call("copy", ident, "--out", dst)
            self.assertEqual(src.read_bytes(), dst.read_bytes())
            call("copy", ident, "--out", dst, success=False)
            call("copy", ident, "--out", root / "copy.wav", success=False)
            call("copy", ident, "--out", dst.with_suffix(".mp3"), success=False)
            call("copy", "bogus", "--out", dst, success=False)
            call("search", "cat", "--semantic", success=False)
            src.write_bytes(b"changed")
            call("copy", ident, "--out", dst.parent / "new.wav", success=False)

    def test_compare(self):
        try:
            import soxr, soundfile  # noqa: F401
        except ImportError:
            self.skipTest("Requires AI audio dependencies")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "library"
            fixture(root)
            env = dict(os.environ, FOLEY_HOME=str(Path(temp) / "cache"))
            subprocess.run(
                [sys.executable, str(REPO / "foley.py"), str(root), "--basic", "--index-only"],
                env=env,
                check=True,
            )

            def cli(*args):
                return json.loads(
                    subprocess.check_output([sys.executable, str(REPO / "sfx.py"), *args], env=env)
                )

            ids = [item["id"] for item in cli("search", "--limit", "2")["results"]]
            dest = Path(temp) / "audition.wav"
            tracks = cli("compare", *ids, "--out", str(dest))["tracks"]
            self.assertEqual([t["id"] for t in tracks], ids)
            self.assertAlmostEqual(tracks[1]["start"], tracks[0]["seconds"] + 0.5, places=4)
            with wave.open(str(dest)) as f:
                self.assertEqual(f.getframerate(), 24000)
                self.assertEqual(f.getnchannels(), 1)
                self.assertAlmostEqual(
                    f.getnframes() / 24000, tracks[1]["start"] + tracks[1]["seconds"], places=4
                )
