import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from categories import CODES, by_name
from scenes import ELEMENTS, LIMITS, MOODS, SCENES, Scenes, compose, read_scene


def library(*files):
    rows = [[path, 10, seconds, 2, 48000] for path, seconds in files]
    return rows, [by_name(path, {})[0] for path, _ in files]


class SceneTests(unittest.TestCase):
    def test_table(self):
        for key, element in ELEMENTS.items():
            self.assertIn(element["role"], LIMITS, key)
            self.assertLessEqual(set(element["codes"]), set(CODES), key)
            self.assertTrue(element["names"] and element["en"], key)
        keys = [k for _, words, _ in SCENES + MOODS for k in words]
        self.assertEqual(len(keys), len(set(keys)))
        for _, _, parts in SCENES + MOODS:
            self.assertLessEqual({p.lstrip("+-") for p in parts}, set(ELEMENTS))

    def test_read_scene(self):
        for text, expected in {
            "깊은 숲  호수": ["숲", "호수"],
            "비오는밤 골목길에서": ["비", "밤", "골목"],
            "눈 덮인 산속의 사원": ["설원", "산", "성당"],
            "Dark forests at NIGHT": ["으스스한", "숲", "밤"],
            # 한 글자 단어가 다른 낱말의 일부일 때는 장면으로 보지 않는다.
            "비밀스럽고 강한 배고픈 눈물": [],
            "": [],
        }.items():
            with self.subTest(text):
                self.assertEqual(read_scene(text), expected)

    def test_night(self):
        day, night = compose(["숲"]), compose(["숲", "밤"])
        self.assertIn("songbird", day)
        self.assertNotIn("owl", day)
        self.assertIn("owl", night)
        self.assertNotIn("songbird", night)

    def test_limits(self):
        names = [" ".join(e["names"][:1] + e["need"][:1]) for e in ELEMENTS.values()]
        rows, _ = library(*((f"a\\{name}.wav", 6) for name in names))
        text = " ".join(name for name, *_ in SCENES + MOODS)
        layers = Scenes(rows, [""] * len(rows)).suggest(text)["layers"]
        for role, limit in LIMITS.items():
            self.assertEqual(sum(x["role"] == role and bool(x["picks"]) for x in layers), limit)

    def layers(self, files, text, engine=None, manual=None):
        rows, codes = library(*files)
        data = Scenes(rows, codes, engine).suggest(text, manual)
        return {x["ko"]: [rows[i][0] for i, _ in x["picks"]] for x in data["layers"]}

    def test_suggest(self):
        found = self.layers(
            [
                ("Nature\\Forest_Ambience_Loop.wav", 60),
                ("Nature\\Forest_Ambience_Short.wav", 1),
                ("Nature\\Lake_Water_Lapping.wav", 40),
                ("Nature\\Lake Shore Calm Waves.wav", 40),
                ("Nature\\Frog_Croak_01.wav", 1),
                ("Nature\\Frog_Croak_02.wav", 1),
                ("Nature\\Toad_Call.wav", 1),
                ("Steps\\Footstep_Grass_01.wav", 0.4),
                ("Steps\\Footstep_Wood_01.wav", 0.4),
                ("Forest Pack\\UI_Click.wav", 0.1),
            ],
            "깊은 숲 호수",
        )
        # 짧은 파일은 바탕음에서 빠지고, 폴더 이름만 맞는 UI 소리는 섞이지 않는다.
        self.assertEqual(found["숲 공기"], ["Nature\\Forest_Ambience_Loop.wav"])
        self.assertIn("Nature\\Lake Shore Calm Waves.wav", found["호숫가"])
        self.assertEqual(found["찰랑이는 물결"], ["Nature\\Lake_Water_Lapping.wav"])
        self.assertEqual(found["풀 밟기"], ["Steps\\Footstep_Grass_01.wav"])
        # 번호만 다른 파일보다 다른 소리를 먼저 보여 준다.
        self.assertEqual(
            [p.split("\\")[1] for p in found["개구리"]],
            ["Frog_Croak_01.wav", "Toad_Call.wav", "Frog_Croak_02.wav"],
        )
        self.assertEqual(found["물새"], [])

    def test_manual_category(self):
        files = [("Field\\Recording 7.wav", 90)]
        self.assertEqual(self.layers(files, "숲")["숲 공기"], [])
        found = self.layers(files, "숲", manual={"Field\\Recording 7.wav": "AMBForst"})
        self.assertEqual(found["숲 공기"], ["Field\\Recording 7.wav"])

    def test_unknown_scene(self):
        files = [("a\\Long.wav", 30), ("a\\Short.wav", 1)]
        self.assertEqual(self.layers(files, "알 수 없는 말"), {})
        engine = Mock()
        engine.query.return_value = {"ids": [1, 0]}
        found = self.layers(files, "알 수 없는 말", engine)
        self.assertEqual(found, {"바탕음 1": ["a\\Long.wav"], "어울리는 소리 1": ["a\\Short.wav"]})

    def test_extra_sounds(self):
        rows, codes = library(
            ("a\\Whale_Song_Deep.wav", 5), ("a\\Whale Splash.wav", 1), ("a\\Song.wav", 3)
        )
        data = Scenes(rows, codes).suggest("몰라요", extra=[("spot", "the song of a whale")])
        self.assertEqual(data["layers"][0]["picks"], [[0, True]])
        data = Scenes(rows, codes).suggest("바다", extra=[("spot", "whale song")])
        self.assertEqual(data["layers"][-1]["en"], "whale song")
        self.assertGreater(len(data["layers"]), 1)

    def test_audio_guess(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("AI dependencies not installed")
        files = [(f"a\\Rec {chr(97 + i)}.wav", 1) for i in range(20)] + [("a\\Owl.wav", 1)]
        rows, codes = library(*files)
        engine = Mock(audio=np.eye(21), valid=np.ones(21, bool))
        # 이름에 단서가 없는 3번 파일만 모든 묘사와 비슷하다.
        engine.embed.return_value = np.eye(21)[3]
        layers = Scenes(rows, codes, engine).suggest("밤 숲")["layers"]
        owl = next(x["picks"] for x in layers if x["ko"] == "부엉이")
        self.assertEqual(sorted(owl), [[3, False], [20, True]])


if __name__ == "__main__":
    unittest.main()
