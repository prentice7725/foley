"""모델 검증 결과를 재사용하되 바뀐 파일은 다시 확인하는지 검사한다."""

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import download


class Download(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.assets = Path(temp.name) / "assets"
        self.models = Path(temp.name) / "models"
        self.assets.mkdir()
        self.file = self.models / "ko" / "model.bin"
        self.manifest(b"good")

    def manifest(self, data):
        self.data = data
        info = dict(url="http://test/", size=len(data), sha256=hashlib.sha256(data).hexdigest())
        (self.assets / "models.json").write_text(json.dumps({"ko/model.bin": info}))

    def install(self, force=False):
        """(해시 계산 횟수, 내려받은 횟수)를 반환한다."""
        with patch.multiple(download, assets=self.assets, models=self.models), patch.object(
            download, "valid", wraps=download.valid
        ) as valid, patch.object(
            download.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(self.data)
        ) as urlopen, contextlib.redirect_stdout(
            io.StringIO()
        ):
            download.install(force)
        return valid.call_count, urlopen.call_count

    def test_reuse(self):
        self.install()
        self.assertEqual(self.install(), (0, 0))
        self.assertEqual(self.install(force=True), (1, 0))
        self.assertEqual(self.install(), (0, 0))

    def test_changed_file(self):
        self.install()
        self.file.write_bytes(b"evil")
        os.utime(self.file, (1, 1))
        self.assertEqual(self.install()[1], 1)
        self.assertEqual(self.file.read_bytes(), b"good")
        self.file.unlink()
        self.assertEqual(self.install()[1], 1)

    def test_new_manifest(self):
        self.install()
        self.manifest(b"next")
        self.assertEqual(self.install()[1], 1)
        self.assertEqual(self.file.read_bytes(), b"next")

    def test_damaged_record(self):
        self.install()
        for data in (b"{", b"[]", b"\xff"):
            (self.models / "verified.json").write_bytes(data)
            self.assertEqual(self.install(), (1, 0))


if __name__ == "__main__":
    unittest.main()
