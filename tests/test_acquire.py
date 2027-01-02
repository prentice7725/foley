"""실제 서비스에 연결하지 않고 가짜 서버로 소리 구하기 흐름을 확인한다."""

import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from test_portable import fixture, REPO

# 제품 코드의 주소만 가짜 서버로 바꿔 실행한다.
DRIVER = """
import sys
sys.path[:0] = [{repo!r}, {app!r}]
import acquire, sfx
url = sys.argv.pop(1)
acquire.OPENVERSE = url + "/v1/"
acquire.ELEVENLABS = url + "/generate"
real = acquire.request
def request(link, *args, **kwargs):
    return real(link.replace("https://cdn.freesound.org", url), *args, **kwargs)
acquire.request = request
sys.stdout.reconfigure(encoding="utf-8")
sys.exit(sfx.main())
""".format(repo=str(REPO), app=str(REPO / "app"))


def item(number, **changes):
    return {
        "title": f"Owl Hoot {number}.wav",
        "url": f"https://cdn.freesound.org/previews/{number}.mp3",
        "foreign_landing_url": f"https://freesound.org/people/x/sounds/{number}",
        "creator": "=someone",
        "license": "cc0",
        "license_version": "1.0",
        "attribution": "credit line",
        "mature": False,
        "duration": 4000,
        "alt_files": [{"filetype": "wav"}],
        **changes,
    }


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, status=200, **headers):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.seen.append((self.path, dict(self.headers), b""))
        if self.path.startswith("/previews/"):
            # 9번은 소리 대신 웹 페이지를, 8번은 다른 주소로 이동하라는 응답을 준다.
            if "/9." in self.path:
                return self.reply(b"<html>")
            if "/8." in self.path:
                return self.reply(b"", 302, Location="/previews/1.mp3")
            return self.reply(b"ID3" + self.path.encode())
        if self.server.limited:
            return self.reply(b"{}", 429, **{"Retry-After": "624"})
        body = json.dumps({"results": self.server.items}).encode()
        self.reply(body, **{"X-RateLimit-Available-anon_search": "7"})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.seen.append((self.path, dict(self.headers), body))
        if "token" in self.path:
            return self.reply(b'{"access_token": "issued"}')
        made = sum(path == "/generate" for path, *_ in self.server.seen)
        if made > self.server.credits:
            return self.reply(b"secret detail", 401)
        self.reply(b"ID3 take %d" % made)


class Acquire(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.root = self.temp / "sounds"
        fixture(self.root)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.seen, self.server.items = [], []
        self.server.credits, self.server.limited = 9, False
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.env = {
            k: v for k, v in os.environ.items() if not k.startswith(("ELEVENLABS", "OPENVERSE"))
        }
        self.env.update(FOLEY_HOME=str(self.temp / "cache"), NO_PROXY="*", no_proxy="*")
        subprocess.run(
            [sys.executable, "-S", str(REPO / "foley.py"), self.root, "--basic", "--index-only"],
            env=self.env,
            check=True,
        )

    def call(self, *args, success=True):
        url = f"http://127.0.0.1:{self.server.server_port}"
        result = subprocess.run(
            [sys.executable, "-S", "-c", DRIVER, url, *map(str, args)],
            cwd=self.temp,
            env=self.env,
            capture_output=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_free(self):
        self.server.items = [
            item(1, license="by-nc"),
            item(2, mature=True),
            item(3, duration=90000),
            item(4, url="https://example.com/4.mp3"),
            item(5, license="by"),
            item(8),
            item(9),
            item(6),
            item(7),
        ]
        out = self.temp / "후보"
        found = self.call("web", "owl  hooting", "--out", out)
        self.assertEqual([x["page"][-1] for x in found["candidates"]], ["6", "7"])
        self.assertEqual((found["download_failures"], found["searches_left_today"]), (2, 7))
        query = parse_qs(urlsplit(self.server.seen[0][0]).query)
        self.assertEqual(
            (query["q"], query["license"], query["source"]),
            (["owl hooting"], ["cc0"], ["freesound"]),
        )
        # 고르기 전에는 라이브러리가 바뀌지 않는다.
        self.assertEqual(self.call("status")["files"], 6)
        first = found["candidates"][0]["file"]
        kept = self.call("keep", first, "--collection", "밤 숲")
        self.assertEqual(kept["kept"][0]["path"], "Openverse\\Owl Hoot 6 FS6.mp3")
        self.assertEqual((kept["collection"], kept["created"], kept["files"]), ("밤 숲", True, 1))
        self.assertEqual(self.call("status")["files"], 7)
        result = self.call("search", "hooting", "--collection", "밤 숲")["results"]
        self.assertEqual([x["id"] for x in result], [kept["kept"][0]["id"]])
        sheet = (self.root / "Openverse/tracklist.csv").read_text(encoding="utf-8-sig")
        self.assertIn("freesound.org/people/x/sounds/6", sheet)
        self.assertIn("'=someone", sheet)
        # 다시 실행해도 파일과 기록이 겹쳐 쌓이지 않는다.
        self.assertEqual(self.call("keep", first, "--collection", "밤 숲")["added"], 0)
        again = (self.root / "Openverse/tracklist.csv").read_text(encoding="utf-8-sig")
        self.assertEqual(again, sheet)
        credit = self.call("web", "owl", "--allow-credit", "--limit", 1, "--out", out)
        self.assertTrue(credit["candidates"][0]["credit_required"])
        self.call("keep", credit["candidates"][0]["file"])
        sheet = (self.root / "Openverse/tracklist.csv").read_text(encoding="utf-8-sig")
        self.assertIn("credit line", sheet)

    def test_refusals(self):
        self.server.items = [item(6)]
        out = self.temp / "out"
        self.call("web", "부엉이", "--out", out, success=False)
        self.call("web", "owl", "--out", self.root / "new", success=False)
        self.assertEqual(self.server.seen, [])
        file = Path(self.call("web", "owl", "--out", out)["candidates"][0]["file"])
        other = out / "other.mp3"
        other.write_bytes(b"ID3")
        self.call("keep", file, other, success=False)
        self.call("keep", file, "--collection", " ", success=False)
        file.write_bytes(b"ID3 changed")
        self.call("keep", file, success=False)
        self.assertFalse((self.root / "Openverse").exists())
        self.server.limited = True
        error = self.call("web", "owl", "--out", out, success=False)["error"]
        self.assertIn("429", error)
        self.assertIn("11 minutes", error)

    def test_openverse_key(self):
        self.env.update(OPENVERSE_CLIENT_ID="me", OPENVERSE_CLIENT_SECRET="hidden")
        self.call("web", "owl", "--out", self.temp / "out")
        self.assertEqual(self.server.seen[1][1]["Authorization"], "Bearer issued")

    def test_paid(self):
        out = self.temp / "made"
        args = ("generate", "deep whale song", "--seconds", 5, "--takes", 2, "--out", out)
        plan = self.call(*args)
        self.assertFalse(plan["generated"])
        self.assertEqual(plan["plan"]["estimated_credits"], 400)
        self.assertFalse(plan["plan"]["key_ready"])
        self.call(*args, "--approve-credits", 400, success=False)
        self.env["ELEVENLABS_API_KEY"] = "hidden-key"
        self.assertTrue(self.call("status")["keys_ready"]["elevenlabs"])
        self.call(*args, "--approve-credits", 399, success=False)
        # 여기까지는 아무 요청도 보내지 않아야 한다.
        self.assertEqual(self.server.seen, [])
        self.server.credits = 1
        made = self.call(*args, "--approve-credits", 400)
        self.assertEqual(len(made["candidates"]), 1)
        self.assertIn("401", made["stopped"])
        self.assertNotIn("secret", made["stopped"])
        sent = json.loads(self.server.seen[0][2])
        self.assertEqual(sent["text"], "deep whale song")
        self.assertEqual(sent["model_id"], "eleven_text_to_sound_v3")
        kept = self.call("keep", made["candidates"][0]["file"])["kept"][0]
        self.assertRegex(kept["path"], r"^AI 생성\\deep whale song AI [0-9a-f]{6}\.mp3$")
        for path in self.temp.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"hidden-key", path.read_bytes())


if __name__ == "__main__":
    unittest.main()
