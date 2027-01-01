"""End-to-end fixture built in a temporary folder, never from a user's sounds."""

import json, math, os, struct, subprocess, sys, tempfile, unittest, wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "app"))
from settings import source
from categories import CODES, by_name


def fixture(folder):
    for i, filename in enumerate(
        [
            "root.wav",
            "UI/버튼 click.wav",
            "UI/UIBeep_Short.wav",
            "소리 모음/metal hit.wav",
            "소리 모음/cat_meow_1.wav",
            "외부/深い/비 rain.wav",
        ]
    ):
        path = folder / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            f.writeframes(
                b"".join(
                    struct.pack(
                        "<h", int(14000 * math.sin(2 * math.pi * (180 + 200 * i) * n / 16000))
                    )
                    for n in range(5000 + i * 1000)
                )
            )


class Portable(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(set(CODES)), 753)
        self.assertEqual(by_name("Animals\\cat_meow_1.wav", {})[0], "ANMLCat")
        self.assertEqual(by_name("UIBeep_Short.wav", {})[0], "UIBeep")

    def test_bounds(self):
        for key in ["..\\sound.wav", "/other.wav", "folder\\..\\x", "X:\\music.wav"]:
            with self.assertRaises(ValueError):
                source(key)

    def test_cached_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            folder = temp / "library"
            fixture(folder)
            (folder / ".wav").write_bytes((folder / "root.wav").read_bytes())
            home = temp / "cache"

            def scan():
                subprocess.run(
                    [
                        sys.executable,
                        "-S",
                        str(REPO / "foley.py"),
                        str(folder),
                        "--basic",
                        "--index-only",
                    ],
                    env=dict(os.environ, FOLEY_HOME=str(home)),
                    check=True,
                )
                return next(home.glob("libraries/*/index.json"))

            index = scan()
            self.assertIn(".wav", [r[0] for r in json.loads(index.read_bytes())])
            os.utime(index, (1000000000, 1000000000))
            self.assertEqual(scan().stat().st_mtime, 1000000000)
            (folder / "tracklist.csv").write_text("root.wav,description")
            scan()
            self.assertEqual(
                json.loads(index.with_name("catalog.json").read_bytes())["root.wav"], "description"
            )
            (folder / ".wav").unlink()
            self.assertEqual(len(json.loads(scan().read_bytes())), 6)

    def test_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            a = temp / "music one"
            b = temp / "다른 폴더"
            fixture(a)
            fixture(b)
            (a / "._fake.wav").write_bytes(b"")
            (a / "readme.txt").write_text("ignored")
            home = temp / "cache"
            env = dict(os.environ, FOLEY_HOME=str(home))
            for folder in (a, b):
                subprocess.run(
                    [
                        sys.executable,
                        "-S",
                        str(REPO / "foley.py"),
                        str(folder),
                        "--basic",
                        "--index-only",
                    ],
                    cwd=temp,
                    env=env,
                    check=True,
                )
            indexes = list(home.glob("libraries/*/index.json"))
            self.assertEqual(len(indexes), 2)
            for file in indexes:
                rows = json.loads(file.read_bytes())
                self.assertEqual(len(rows), 6)
                self.assertIn("UI\\버튼 click.wav", [r[0] for r in rows])
                self.assertTrue(all(r[2] > 0 for r in rows))


if __name__ == "__main__":
    unittest.main()
