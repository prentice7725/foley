from sfx import agent_config
from preferences import Conflict, open_library
from duplicates import Finder
from scenes import Scenes
import hashlib
import sqlite3
import json, os, re, webbrowser, struct, subprocess, shutil, mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from settings import web, assets, base, source, root, library_id
from categories import ROWS, label, by_name


def index_version(data):
    return hashlib.sha256(library_id.encode() + data).hexdigest()


def page(ai):
    config = json.dumps(
        dict(
            library=library_id,
            version=version,
            root=os.path.join(str(root), ""),
            name=root.name or str(root),
            sep=os.sep,
            ai=ai,
            importLegacy=(base / "legacy-browser").is_file(),
        )
    ).replace("<", r"\u003c")
    content = (web / "player.html").read_bytes().replace(b"/*CONFIG*/null", config.encode())
    for key, name in [
        ("CONTEXT", "context.js"),
        ("DISCOVERY", "discovery.js"),
        ("REVIEW", "review.js"),
        ("PREFERENCES", "preferences.js"),
        ("ATLAS", "atlas.js"),
        ("WAVE", "wave.js"),
        ("COLLECTIONS", "collections.js"),
        ("DUPLICATES", "duplicates.js"),
        ("SCENES", "scenes.js"),
        ("MAPCSS", "atlas.css"),
        ("STUDIO", "studio.css"),
    ]:
        content = content.replace(("/*" + key + "*/").encode(), (web / name).read_bytes())
    return content


def serve(port, ai, show_map, open_browser):
    global version, library, engine, rows, static, url, sf, np, preferences, finder, scenes
    url = f"http://127.0.0.1:{port}/"
    # 색인을 모두 불러온 뒤에야 포트 오류를 알리지 않도록 먼저 연다.
    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError as e:
        raise SystemExit(
            f"Cannot bind port {port}. Close the existing Sori Depot server or use --port. {e}"
        )
    data = (base / "index.json").read_bytes()
    version = index_version(data)
    rows = json.loads(data)
    catalog = (base / "catalog.json").read_bytes()
    library = engine = sf = None
    coords = {}
    if ai:
        import numpy as np, soundfile as sf
        from library import Library
        from retrieval import Search

        library = Library(rows)
        ucs = json.loads((base / "ucs.json").read_bytes())
        engine = Search(rows, ucs["paths"])
        cats = [ucs["paths"].get(p, ["", "미분류"]) for p, *_ in rows]
        layout = json.loads((base / "map.json").read_bytes())
        coords = dict(zip(layout["files"], layout["xy"]))
    else:
        meta = json.loads(catalog)
        cats = [by_name(p, meta) for p, *_ in rows]
    hints = {}
    if ai:
        from ucs_vectors import vector_path
        from review import conflicts

        hints = conflicts(engine.audio, np.load(vector_path()), [label(r) for r in ROWS], cats)
    agent = agent_config(root, rows, base)
    preferences = open_library(base, rows, [r["CatID"] for r in ROWS], agent["ids"])
    scenes = Scenes(rows, [c[0] for c in cats], engine)
    finder = Finder(rows, source, base / "duplicates.json")
    static = {
        "/": page(ai),
        "/Pretendard.woff2": (assets / "Pretendard.woff2").read_bytes(),
        "/index.json": data,
        "/catalog.json": catalog,
        "/ai.json": library.body if ai else b"[]",
        "/map.json": json.dumps([coords.get(p) for p, *_ in rows]).encode(),
        "/ucs.json": json.dumps(
            {
                "categories": [label(r) for r in ROWS],
                "items": cats,
                "review": hints,
                "learning": ai,
                "agent": agent,
                "count": int(engine.valid.sum()) if ai else 0,
            }
        ).encode(),
    }
    print(url, flush=True)
    if open_browser:
        webbrowser.open(url + ("#map" if show_map else ""))
    with server:
        server.serve_forever()


class Server(ThreadingHTTPServer):
    # Windows에서 이 옵션을 켜면 이미 실행 중인 Sori Depot와 같은 포트를 함께 열 수 있다.
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if (
            self.headers.get("Host") != url.split("/")[2]
            or self.headers.get("Origin") != url.rstrip("/")
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        if self.path not in (
            "/preferences/load",
            "/preferences/edit",
            "/preferences/collections",
            "/duplicates",
        ):
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16 * 1024**2:
                return self.send_error(413)
            data = json.loads(self.rfile.read(size))
            if data["library"] != library_id:
                return self.send_error(409)
            if self.path == "/preferences/load":
                preferences.migrate(data.get("entries", {}), complete=data.get("complete", []))
                result = preferences.read()[0]
            elif self.path == "/preferences/collections":
                if data["action"] != "list":
                    preferences.edit_collection(
                        data["action"],
                        data.get("id"),
                        data.get("name"),
                        data.get("path"),
                        data.get("paths"),
                    )
                result = preferences.collections()
            elif self.path == "/duplicates":
                # 결과는 목록 순번으로 전달하므로 다른 색인을 보는 창에는 주지 않는다.
                if data["version"] != version:
                    return self.send_error(409)
                result = finder.handle(data["action"])
            else:
                preferences.write(data["path"], data["before"], data["changes"])
                result = {"saved": True}
            body = json.dumps(result).encode()
        except Conflict:
            return self.send_error(409)
        except (ValueError, TypeError, KeyError, RecursionError):
            return self.send_error(400)
        except sqlite3.Error:
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != url.split("/")[2]:
            return self.send_error(403)
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.send_error(403)
        req = urlsplit(self.path)
        p = req.path
        params = parse_qs(req.query)
        indexed = (
            p.startswith(("/play/", "/similar/"))
            or p in ("/meaning", "/scene")
            or p.endswith(".json")
        )
        if indexed and params.get("v") != [version]:
            return self.send_error(409, "Library index changed. Reload Sori Depot.")
        if p.startswith("/play/"):
            if (
                not p[6:].isascii()
                or not p[6:].isdigit()
                or len(p) > 15
                or int(p[6:]) >= len(rows)
                or params.get("library") != [library_id]
            ):
                return self.send_error(404)
            try:
                path = source(rows[int(p[6:])][0])
            except (ValueError, OSError):
                return self.send_error(404)
            if not os.path.isfile(path):
                return self.send_error(404)
            return self.play(path)
        if p in static:
            body = static[p]
        elif p == "/meaning" and engine:
            q = params.get("q", [""])[0].strip()
            if not q or len(q) > 240:
                return self.send_error(400)
            try:
                body = json.dumps(engine.query(q)).encode()
            except ValueError as e:
                body = json.dumps({"error": str(e)}).encode()
        elif p == "/scene":
            q = params.get("q", [""])[0].strip()
            if not q or len(q) > 240:
                return self.send_error(400)
            try:
                saved = preferences.read()[0]
                manual = {
                    path: x["review"]["ucs"]
                    for path, x in saved.items()
                    if x.get("review", {}).get("ucs")
                }
                body = json.dumps(scenes.suggest(q, manual)).encode()
            except ValueError as e:
                body = json.dumps({"error": str(e)}).encode()
            except sqlite3.Error:
                return self.send_error(503)
        elif (
            library
            and p.startswith("/similar/")
            and p[9:].isascii()
            and p[9:].isdigit()
            and len(p) < 17
            and int(p[9:]) < len(rows)
        ):
            focus = params.get("focus", ["all"])[0]
            if focus == "learn":
                from review import neighbors

                body = json.dumps(neighbors(library, engine, int(p[9:]))).encode()
            else:
                body = json.dumps(library.similar(int(p[9:]), focus)).encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header(
            "Content-Type",
            {"/": "text/html; charset=utf-8", "/Pretendard.woff2": "font/woff2"}.get(
                p, "application/json"
            ),
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def span(self, size):
        """Range 헤더를 (시작, 끝, 부분 응답 여부)로 바꾼다. 범위를 벗어나면 None을 반환한다."""
        match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", self.headers.get("Range", ""))
        if not match or not any(match.groups()):
            return 0, size, False
        first, last = match.groups()
        if not first:
            start, end = max(0, size - int(last)), size
        else:
            start, end = int(first), min(size, int(last) + 1) if last else size
            if last and int(last) < start:
                return 0, size, False
        return (start, end, True) if start < end else None

    def media_headers(self, kind, size, start, end, partial):
        # 브라우저는 범위 요청을 지원하는 응답에서만 재생 위치를 옮길 수 있다.
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", kind)
        self.send_header("Accept-Ranges", "bytes")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end - 1}/{size}")
        self.send_header("Content-Length", str(end - start))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()

    def unsatisfiable(self, size):
        self.send_response(416)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def play(self, path):
        if sf is None and (
            not shutil.which("ffmpeg")
            or path.lower().endswith((".wav", ".mp3", ".ogg", ".opus", ".flac", ".m4a"))
        ):
            return self.original(path)
        return self.decode(path)

    def original(self, path):
        try:
            stream = open(path, "rb")
        except OSError:
            return self.send_error(404)
        with stream as f:
            size = os.fstat(f.fileno()).st_size
            span = self.span(size) if size else (0, 0, False)
            if span is None:
                return self.unsatisfiable(size)
            start, end, partial = span
            kind = (
                "audio/mp4"
                if path.lower().endswith(".m4a")
                else mimetypes.guess_type(path)[0] or "application/octet-stream"
            )
            try:
                self.media_headers(kind, size, start, end, partial)
                f.seek(start)
                left = end - start
                while left:
                    block = f.read(min(65536, left))
                    if not block:
                        break
                    self.wfile.write(block)
                    left -= len(block)
            except ConnectionError:
                pass

    def decode(self, path):
        # Stream PCM without the process startup cost on rapid audition.
        try:
            f = sf.SoundFile(path) if sf else None
        except (RuntimeError, OSError, ValueError):
            f = None
        if f is not None:
            with f:
                n, c, r = len(f), f.channels, f.samplerate
                size = n * c * 2
                if c <= 2 and 8000 <= r <= 192000 and 0 < size < 4294967259:
                    header = struct.pack(
                        "<4sI4s4sIHHIIHH4sI",
                        b"RIFF",
                        size + 36,
                        b"WAVE",
                        b"fmt ",
                        16,
                        1,
                        c,
                        r,
                        r * c * 2,
                        c * 2,
                        16,
                        b"data",
                        size,
                    )
                    span = self.span(size + 44)
                    if span is None:
                        return self.unsatisfiable(size + 44)
                    start, end, partial = span
                    frame, skip = divmod(max(0, start - 44), c * 2)
                    try:
                        if frame:
                            f.seek(frame)
                        self.media_headers("audio/wav", size + 44, start, end, partial)
                        head = header[start:end]
                        self.wfile.write(head)
                        left = end - start - len(head)
                        while left > 0:
                            block = f.read(16384, dtype="float32")
                            if not block.size:
                                break
                            pcm = np.clip(block * 32768, -32768, 32767).astype("<i2").tobytes()
                            pcm = pcm[skip : skip + left]
                            self.wfile.write(pcm)
                            left -= len(pcm)
                            skip = 0
                    except (ConnectionError, OSError, RuntimeError):
                        pass
                    return
        if not shutil.which("ffmpeg"):
            return self.original(path)
        with subprocess.Popen(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-i",
                path,
                "-vn",
                "-ac",
                "2",
                "-ar",
                "44100",
                "-f",
                "wav",
                "pipe:1",
            ],
            stdout=subprocess.PIPE,
        ) as proc:
            try:
                buf = proc.stdout.read(16384)
                if not buf:
                    return self.send_error(422)
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                while buf:
                    self.wfile.write(buf)
                    buf = proc.stdout.read(65536)
            except (ConnectionError, OSError):
                pass
            finally:
                if proc.poll() is None:
                    proc.kill()

    def log_message(self, *args):
        pass
