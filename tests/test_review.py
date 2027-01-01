"""Optional AI checks use synthetic vectors only."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Requires optional AI dependencies")
class Review(unittest.TestCase):
    def test_disagreement(self):
        from review import conflicts

        categories = [
            ("cat", "animals"),
            ("dog", "animals"),
            ("alarm", "alarms"),
            ("old", "ARCHIVED"),
        ]
        audio = np.array(
            [
                [0.6, 0.1, 0.2, 0.7],
                [0.6, 0.58, 0.1, 0],
                [0.6, 0.1, 0.49, 0],
                [0.6, 0.2, 0.1, 0],
                [0.48, 0.1, 0.1, 0],
            ]
        )
        items = [
            ("alarm", "name"),
            ("alarm", "name"),
            ("alarm", "name"),
            ("dog", "name"),
            ("alarm", "CatID"),
        ]
        self.assertEqual(conflicts(audio, np.eye(4), categories, items), {0: "cat"})

    def test_neighbors(self):
        from review import neighbors

        library = SimpleNamespace(
            at={1: 0, 2: 1, 3: 2, 4: 3},
            ids=np.arange(1, 5),
            v=np.array([[1.0, 0], [1.0, 0], [0, 1], [1.0, 0]]),
        )
        engine = SimpleNamespace(
            valid=[False, True, True, True, True],
            audio=np.array([[0.0, 0], [1.0, 0], [1.0, 0], [1.0, 0], [0.0, 1]]),
        )
        self.assertEqual(neighbors(library, engine, 1), [[2, 1.0]])
        self.assertEqual(neighbors(library, engine, 0), [])
