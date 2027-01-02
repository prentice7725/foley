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
            # 같은 이름이면 대소문자와 상관없이 기존 컬렉션에 더한다.
            other = next(x["id"] for x in call("search")["results"] if x["id"] != ident)
            saved = call("collect", "Night", ident, ident)
            self.assertEqual((saved["created"], saved["added"], saved["files"]), (True, 1, 1))
            saved = call("collect", "night", ident, other)
            self.assertEqual((saved["created"], saved["added"], saved["files"]), (False, 1, 2))
            call("collect", "Night", ident, "bogus", success=False)
            call("collect", " ", ident, success=False)
            self.assertEqual(call("collections")["collections"][1], {"name": "Night", "files": 2})
            scene = call("scene", "골목")
            self.assertEqual(scene["recognized"], ["골목"])
            picked = next(x for x in scene["layers"] if x["sound"] == "고양이")
            self.assertEqual((picked["role"], picked["prompt"]), ("spot", "cat meowing"))
            self.assertIn(ident, [x["id"] for x in picked["candidates"]])
            self.assertEqual(picked["candidates"][0]["matched_by"], "metadata")
            self.assertIn("사이렌", [x["sound"] for x in scene["missing"]])
            self.assertEqual(
                call("scene", "몰라요"), {"recognized": [], "layers": [], "missing": []}
            )
            extra = call("scene", "몰라요", "--sound", "spot:cat")["layers"]
            self.assertIn(ident, [x["id"] for x in extra[0]["candidates"]])
            call("scene", "골목", "--sound", "cat", success=False)
            call("scene", "골목", "--semantic", success=False)
            call("scene", "골목", "--limit", 0, success=False)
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
            reel = Path(temp) / "scene.wav"
            args = ("mix", "--bed", ids[0], "--spot", ids[1], "--seconds", "12", "--out")
            mixed = cli(*args, str(reel))["tracks"]
            self.assertEqual([t["role"] for t in mixed], ["bed", "spot"])
            self.assertGreater(len(mixed[0]["starts"]), 1)
            with wave.open(str(reel)) as f:
                self.assertEqual((f.getnchannels(), f.getnframes()), (2, 12 * 44100))
                data = f.readframes(f.getnframes())
            self.assertTrue(any(data))
            again = Path(temp) / "again.wav"
            cli(*args, str(again))
            self.assertEqual(again.read_bytes(), reel.read_bytes())
            self.assertAlmostEqual(tracks[1]["start"], tracks[0]["seconds"] + 0.5, places=4)
            with wave.open(str(dest)) as f:
                self.assertEqual(f.getframerate(), 24000)
                self.assertEqual(f.getnchannels(), 1)
                self.assertAlmostEqual(
                    f.getnframes() / 24000, tracks[1]["start"] + tracks[1]["seconds"], places=4
                )
