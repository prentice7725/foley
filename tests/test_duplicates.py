"""내용이 같은 파일 찾기와 캐시, 중지, 서버 요청을 확인한다."""

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / "app")]
import duplicates, server

LARGE = duplicates.SAMPLE * 3


class Duplicates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "duplicates.json"
        middle = bytearray(LARGE)
        middle[LARGE // 2] = 1
        self.contents = {
            "a.wav": b"same" * 10,
            "b.wav": b"same" * 10,
            "c.wav": b"diff" * 10,
            "big1.wav": bytes(LARGE),
            "big2.wav": bytes(LARGE),
            # 앞뒤가 같고 가운데만 다르다.
            "big3.wav": bytes(middle),
            "empty1.wav": b"",
            "empty2.wav": b"",
        }
        for name, data in self.contents.items():
            (self.root / name).write_bytes(data)
        self.rows = [[name, len(data), 0, 0, 0] for name, data in self.contents.items()]

    def source(self, name):
        return str(self.root / name)

    def find(self, **options):
        groups, skipped = duplicates.find(self.rows, self.source, self.cache, **options)
        return [[self.rows[i][0] for i in g] for g in groups], skipped

    def test_exact_content_and_cache(self):
        expected = [["big1.wav", "big2.wav"], ["a.wav", "b.wav"]]
        self.assertEqual(self.find(), (expected, 0))
        with patch.object(duplicates, "digest", side_effect=AssertionError("cached")):
            self.assertEqual(self.find(), (expected, 0))
        # 크기가 같아도 수정 시각이 바뀌면 다시 읽는다.
        target = self.root / "b.wav"
        target.write_bytes(b"new!" * 10)
        os.utime(target, ns=(1, 1))
        self.assertEqual(self.find(), (expected[:1], 0))
        self.cache.write_bytes(b'{"a.wav": [1, 2]}')
        self.assertEqual(self.find(), (expected[:1], 0))
        for name, data in self.contents.items():
            if name != "b.wav":
                self.assertEqual((self.root / name).read_bytes(), data)

    def test_missing_changed_and_linked_files(self):
        (self.root / "a.wav").unlink()
        (self.root / "big2.wav").write_bytes(b"short")
        self.assertEqual(self.find(), ([], 2))
        try:
            os.link(self.root / "c.wav", self.root / "a.wav")
        except OSError:
            self.skipTest("Hard links unavailable")
        self.assertEqual(self.find(), ([], 1))

    def test_cancel_keeps_finished_work(self):
        calls = iter(range(100))
        with self.assertRaises(duplicates.Cancelled):
            self.find(stopped=lambda: next(calls) >= 2)
        self.assertEqual(len(json.loads(self.cache.read_text())), 2)
        self.assertEqual(len(self.find()[0]), 2)

    def test_server(self):
        finder = duplicates.Finder(self.rows, self.source, self.cache)
        with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as httpd:
            host, port = httpd.server_address
            url = f"http://{host}:{port}/"

            def post(action, version="v", origin=url.rstrip("/")):
                conn = http.client.HTTPConnection(host, port, timeout=5)
                try:
                    body = json.dumps(
                        {"library": server.library_id, "version": version, "action": action}
                    )
                    headers = {"Content-Type": "application/json", "Origin": origin}
                    conn.request("POST", "/duplicates", body, headers)
                    response = conn.getresponse()
                    data = response.read()
                    return response.status, json.loads(data) if response.status == 200 else None
                finally:
                    conn.close()

            with patch.multiple(server, create=True, url=url, version="v", finder=finder):
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    self.assertEqual(post("start", version="old")[0], 409)
                    self.assertEqual(post("start", origin="http://example.com")[0], 403)
                    self.assertEqual(post("delete")[0], 400)
                    self.assertEqual(post("status"), (200, {"state": "idle"}))
                    status, data = post("start")
                    deadline = time.monotonic() + 10
                    while data["state"] == "running" and time.monotonic() < deadline:
                        time.sleep(0.02)
                        status, data = post("status")
                    self.assertEqual(
                        data, {"state": "done", "groups": [[3, 4], [0, 1]], "skipped": 0}
                    )
                finally:
                    httpd.shutdown()
                    thread.join()


if __name__ == "__main__":
    unittest.main()
