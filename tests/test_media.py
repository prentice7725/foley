"""접근 불가 폴더, WAV 형식, 팩 목록과 재생 위치 이동에 대한 회귀 테스트."""

import contextlib
import http.client
import io
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / "app")]
import catalog, scan, server


def riff(tag, channels, rate, bits, frames, subtype=None):
    align = channels * bits // 8
    fmt = struct.pack("<HHIIHH", tag, channels, rate, rate * align, align, bits)
    if subtype:
        fmt += struct.pack("<HHIH14s", 22, bits, 3, subtype, bytes(14))
    data = bytes(frames * align)
    # 홀수 길이 청크 뒤의 패딩도 함께 확인한다.
    body = (
        b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"junk" + struct.pack("<I", 3) + b"abc\0"
    )
    body += b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


class Library(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "audio"
        (self.root / "pack").mkdir(parents=True)

    def scan(self):
        with patch.multiple(scan, root=self.root, base=self.base), patch.multiple(
            catalog, root=self.root, base=self.base
        ), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            scan.scan()
        return json.loads((self.base / "index.json").read_bytes())

    def test_unreadable_folder(self):
        (self.root / "a.mp3").write_bytes(b"x")
        (self.root / "locked").mkdir()
        (self.root / "locked" / "b.mp3").write_bytes(b"x")
        real = os.scandir

        def scandir(path):
            if os.path.basename(path) == blocked:
                raise PermissionError("denied")
            return real(path)

        with patch.object(os, "scandir", scandir):
            blocked = "locked"
            self.assertEqual([r[0] for r in self.scan()], ["a.mp3"])
            blocked = "audio"
            with self.assertRaises(PermissionError):
                self.scan()
        # 접근 권한이 돌아오면 다음 스캔에서 파일도 다시 나타난다.
        self.assertEqual(len(self.scan()), 2)

    def test_wav_formats(self):
        for name, data in {
            "float": riff(3, 2, 48000, 32, 24000),
            "wide": riff(0xFFFE, 1, 96000, 24, 96000, 1),
            "adpcm": riff(2, 1, 8000, 8, 8000),
            "broken": b"RIFF",
        }.items():
            (self.root / f"{name}.wav").write_bytes(data)
        rows = {r[0]: r[2:] for r in self.scan()}
        self.assertEqual(rows["float.wav"], [0.5, 2, 48000])
        self.assertEqual(rows["wide.wav"], [1.0, 1, 96000])
        self.assertEqual(rows["adpcm.wav"], [0, 0, 0])
        self.assertEqual(rows["broken.wav"], [0, 0, 0])

    def test_track_list(self):
        names = ["버튼.wav", "b.flac", "c.aiff", "d.opus"]
        for name in names:
            (self.root / "pack" / name).write_bytes(b"x")
        text = "".join(f"{name},설명 {i}\n" for i, name in enumerate(names))
        for encoding in ("utf-8", "cp949"):
            with self.subTest(encoding):
                (self.root / "pack" / "tracklist.csv").write_bytes(text.encode(encoding))
                self.scan()
                found = json.loads((self.base / "catalog.json").read_bytes())
                self.assertEqual(
                    found, {"pack\\" + name: f"설명 {i}" for i, name in enumerate(names)}
                )

    def test_western_text(self):
        for text in ("a.wav,Bird’s café", "a.wav,Whoosh – fast", "a.wav,“Hit”"):
            self.assertEqual(catalog.decode_text(text.encode("cp1252")), text)

    def test_wide_sheet(self):
        cells = "".join(
            f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'
            for ref, value in [("A1", "a.wav"), ("B1", "설명"), ("AA1", "other"), ("BC1", "other")]
        )
        file = self.base / "file list.xlsx"
        with zipfile.ZipFile(file, "w") as z:
            z.writestr(
                "xl/worksheets/sheet1.xml",
                f"<worksheet><sheetData><row>{cells}</row></sheetData></worksheet>",
            )
        self.assertEqual(list(catalog.read_list(file)), [["a.wav", "설명", ""]])


class Seeking(unittest.TestCase):
    def serve(self, path, **state):
        httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        host, port = httpd.server_address
        patcher = patch.multiple(
            server,
            create=True,
            url=f"http://{host}:{port}/",
            source=lambda p: str(path),
            rows=[["a"]],
            version="v",
            **state,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        def stop():
            httpd.shutdown()
            thread.join()
            httpd.server_close()

        self.addCleanup(stop)

        def get(span=None):
            conn = http.client.HTTPConnection(host, port, timeout=3)
            with contextlib.closing(conn):
                conn.request(
                    "GET",
                    f"/play/0?library={server.library_id}&v=v",
                    headers={"Range": span} if span else {},
                )
                response = conn.getresponse()
                return response.status, response.getheader("Content-Range"), response.read()

        return get

    def check(self, get, full):
        n = len(full)
        self.assertEqual(get(), (200, None, full))
        self.assertEqual(get("bytes=0-"), (206, f"bytes 0-{n - 1}/{n}", full))
        for first, last in [(0, 9), (20, 60), (44, 44), (45, 50), (51, n - 1), (n - 1, n + 99)]:
            end = min(last, n - 1)
            self.assertEqual(
                get(f"bytes={first}-{last}"),
                (206, f"bytes {first}-{end}/{n}", full[first : end + 1]),
            )
        self.assertEqual(get("bytes=99-"), (206, f"bytes 99-{n - 1}/{n}", full[99:]))
        self.assertEqual(get("bytes=-7"), (206, f"bytes {n - 7}-{n - 1}/{n}", full[-7:]))
        self.assertEqual(get(f"bytes={n}-"), (416, f"bytes */{n}", b""))
        for ignored in ("bytes=5-2", "bytes=-", "bytes=0-1,4-5", "items=0-1"):
            self.assertEqual(get(ignored), (200, None, full))

    def test_original(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "a.mp3"
            full = bytes(range(256)) * 600
            path.write_bytes(full)
            self.check(self.serve(path, sf=None), full)

    def test_decoded(self):
        try:
            import numpy as np, soundfile as sf
        except ImportError:
            self.skipTest("AI dependencies not installed")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "a.flac"
            sound = np.random.default_rng(0).uniform(-0.5, 0.5, (40000, 2))
            sf.write(path, sound, 48000)
            get = self.serve(path, sf=sf, np=np)
            full = get()[2]
            self.assertEqual(len(full), 44 + 40000 * 4)
            self.check(get, full)


if __name__ == "__main__":
    unittest.main()
