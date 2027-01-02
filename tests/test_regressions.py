import http.client
import json
import sys
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / "app")]
import catalog, scan, server, sfx, ucs_vectors


class RegressionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "audio"
        self.root.mkdir()
        self.file = self.root / ".wav"
        with wave.open(str(self.file), "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", ""))
            wav.writeframes(bytes(16000))

    def test_locked_wav_retried_without_rescan(self):
        with patch.multiple(scan, root=self.root, base=self.base), patch.multiple(
            catalog, root=self.root, base=self.base
        ):
            stamp = self.base / "inventory.sha256"
            index = self.base / "index.json"
            scan.scan()
            with patch.object(wave, "open", side_effect=PermissionError("locked")):
                scan.scan(force=True)
            self.assertFalse(stamp.exists())
            self.assertEqual(json.loads(index.read_bytes())[0][2], 0)
            scan.scan()
            self.assertTrue(stamp.exists())
            self.assertEqual(json.loads(index.read_bytes())[0][2], 1)

    def test_catalog_code_invalidates_scan(self):
        script = self.base / "scan.py"
        script.write_bytes(b"one")
        rules = self.base / "catalog.py"
        rules.write_bytes(b"one")
        with patch.object(scan, "__file__", str(script)):
            old = scan.fingerprint([]).digest()
            rules.write_bytes(b"two")
            self.assertNotEqual(old, scan.fingerprint([]).digest())

    def test_taxonomy_invalidates_vectors(self):
        (self.base / "models.json").write_bytes(b"{}")
        rules = self.base / "ucs.csv"
        with patch.object(ucs_vectors, "assets", self.base):
            rules.write_bytes(b"old")
            old = ucs_vectors.vector_path()
            rules.write_bytes(b"new")
            self.assertNotEqual(old, ucs_vectors.vector_path())

    def test_copy_and_preview_dot_wav(self):
        row = [self.file.name, self.file.stat().st_size]
        dst = self.base / "copy.wav"
        with patch.object(sfx, "root", self.root, create=True), patch(
            "shutil.which", return_value=None
        ):
            sfx.copy_asset(row, dst)
            self.assertEqual(dst.read_bytes(), self.file.read_bytes())
            with self.assertRaisesRegex(ValueError, "outside"):
                sfx.clip(row, SimpleNamespace(seconds=1, start=2))

    def test_stale_tab_and_original_m4a(self):
        path = self.root / "a.m4a"
        path.write_bytes(b"original")
        rows = [["a.m4a"], ["b.wav"]]
        version = server.index_version(json.dumps(rows).encode())
        stale = server.index_version(json.dumps(rows[1:]).encode())
        sf = Mock()
        sf.SoundFile.side_effect = RuntimeError("unsupported")
        library = Mock()
        library.similar.return_value = []
        with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as httpd:
            host, port = httpd.server_address

            def get(endpoint, v):
                conn = http.client.HTTPConnection(host, port, timeout=3)
                try:
                    conn.request("GET", f"/{endpoint}?library={server.library_id}&v={v}")
                    response = conn.getresponse()
                    return response.status, response.read()
                finally:
                    conn.close()

            with patch.multiple(
                server,
                create=True,
                url=f"http://{host}:{port}/",
                source=lambda p: str(self.root / p),
                rows=rows,
                version=version,
                library=library,
                static={},
                sf=sf,
            ), patch("shutil.which", return_value=None):
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    for endpoint in ("play/0", "similar/0", "map.json"):
                        self.assertEqual(get(endpoint, stale)[0], 409)
                    library.similar.assert_not_called()
                    sf.SoundFile.assert_not_called()
                    self.assertEqual(get("play/0", version), (200, b"original"))
                    self.assertEqual(get("similar/0", version)[0], 200)
                    self.assertEqual(get("similar/2", version)[0], 404)
                finally:
                    httpd.shutdown()
                    thread.join()

    def test_page_assets(self):
        with patch.object(server, "version", "v", create=True):
            self.assertNotRegex(server.page(True), rb"/\*[A-Z]+\*/")

    def test_port_conflict(self):
        with server.Server(("127.0.0.1", 0), server.Handler) as first:
            with self.assertRaises(OSError):
                server.Server(first.server_address, server.Handler).server_close()

    def test_coin_priority(self):
        try:
            import retrieval
        except ModuleNotFoundError as exc:
            if exc.name not in ("numpy", "onnxruntime", "tokenizers"):
                raise
            self.skipTest("AI dependencies not installed")
        np = retrieval.np
        with patch.object(retrieval, "vecs", return_value=np.array([[0.2, 0.98], [0.0, 1.0]])):
            search = retrieval.Search([["a.wav", 0, 1], ["b.wav", 0, 1]], {"b.wav": ["OBJCoin"]})
        search.text = Mock()
        search.text.translate.return_value = "coin"
        search.text.embed.return_value = np.array([1.0, 0.0])
        result = search.query("동전")
        self.assertEqual(result["pure"], [0, 1])
        self.assertEqual(result["ids"], [1, 0])
