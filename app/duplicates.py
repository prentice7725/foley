"""내용이 완전히 같은 파일을 찾는다. 파일을 읽기만 하고 바꾸거나 지우지 않는다."""

import hashlib
import json
import os
import sys
import threading

SAMPLE = 64 * 1024
BLOCK = 1024**2


class Cancelled(Exception):
    pass


def load_cache(file):
    """깨진 캐시는 버리고 다시 계산한다."""
    try:
        data = json.loads(file.read_bytes())
        return {
            path: entry
            for path, entry in data.items()
            if isinstance(entry, list)
            and len(entry) == 4
            and isinstance(entry[2], str)
            and (entry[3] is None or isinstance(entry[3], str))
        }
    except (OSError, ValueError, AttributeError, RecursionError):
        return {}


def save_cache(file, data):
    try:
        tmp = file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf8")
        tmp.replace(file)
    except OSError as exc:
        print(f"Cannot save duplicate cache: {exc}", file=sys.stderr)


def signature(info):
    return info.st_size, info.st_mtime_ns


def digest(path, expected, sample, advance):
    """sample이면 앞뒤 일부만 읽는다. 읽는 동안 바뀐 파일은 비교하지 않는다."""
    value = hashlib.sha256()
    size = expected[0]
    with open(path, "rb") as f:
        if signature(os.fstat(f.fileno())) != expected:
            raise OSError("File changed")
        if sample and size > SAMPLE * 2:
            value.update(f.read(SAMPLE))
            f.seek(size - SAMPLE)
            value.update(f.read(SAMPLE))
        else:
            while block := f.read(BLOCK):
                value.update(block)
                advance(len(block))
        if signature(os.fstat(f.fileno())) != expected:
            raise OSError("File changed")
    return value.hexdigest()


def clusters(indexes, key):
    """같은 키가 둘 이상인 묶음만 남긴다."""
    found = {}
    for i in indexes:
        found.setdefault(key(i), []).append(i)
    return [group for group in found.values() if len(group) > 1]


def find(rows, source, cache_file, report=lambda *args: None, stopped=lambda: False):
    """크기, 앞뒤 일부, 전체 내용 순으로 좁혀 읽는 양을 줄인다."""

    def check():
        if stopped():
            raise Cancelled()

    old, cache, files, skipped = load_cache(cache_file), {}, {}, 0
    seen = set()
    sizes = [g for g in clusters(range(len(rows)), lambda i: rows[i][1]) if rows[g[0]][1]]
    total = sum(map(len, sizes))
    count = 0
    similar = []
    try:
        for group in sizes:
            for i in group:
                check()
                count += 1
                report("sample", count, total)
                name, size = rows[i][:2]
                try:
                    path = source(name)
                    info = os.stat(path)
                    if info.st_size != size:
                        raise OSError("File changed")
                    # 하드 링크는 디스크를 더 쓰지 않으므로 중복으로 세지 않는다.
                    if info.st_ino:
                        if (info.st_dev, info.st_ino) in seen:
                            continue
                        seen.add((info.st_dev, info.st_ino))
                    entry = old.get(name)
                    if not entry or tuple(entry[:2]) != signature(info):
                        sample = digest(path, signature(info), True, lambda n: None)
                        entry = [*signature(info), sample, sample if size <= SAMPLE * 2 else None]
                except (OSError, ValueError):
                    skipped += 1
                    continue
                cache[name] = entry
                files[i] = path
            similar += clusters([i for i in group if i in files], lambda i: cache[rows[i][0]][2])
        pending = [i for group in similar for i in group if not cache[rows[i][0]][3]]
        total = sum(rows[i][1] for i in pending)
        read = 0
        for i in pending:
            entry = cache[rows[i][0]]

            def advance(n):
                nonlocal read
                check()
                read += n
                report("content", min(read, total), total)

            check()
            try:
                entry[3] = digest(files[i], tuple(entry[:2]), False, advance)
            except OSError:
                skipped += 1
    finally:
        # 중지해도 이미 읽은 결과는 다음에 다시 쓴다.
        save_cache(cache_file, {**old, **cache} if stopped() else cache)
    result = []
    for group in similar:
        result += clusters(
            [i for i in group if cache[rows[i][0]][3]], lambda i: cache[rows[i][0]][3]
        )
    result.sort(key=lambda g: (-rows[g[0]][1] * (len(g) - 1), g[0]))
    return result, skipped


class Finder:
    """서버가 요청에 계속 응답하도록 검사는 별도 스레드 하나에서만 한다."""

    def __init__(self, rows, source, cache_file):
        self.args = rows, source, cache_file
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        self.state = {"state": "idle"}

    def start(self):
        with self.lock:
            # 중지 직후 다시 시작하면 아직 멈추지 않은 검사를 그대로 이어 간다.
            self.stop.clear()
            if self.thread and self.thread.is_alive():
                return
            self.state = {"state": "running", "phase": "sample", "done": 0, "total": 0}
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()

    def report(self, phase, done, total):
        self.state = {"state": "running", "phase": phase, "done": done, "total": total}

    def run(self):
        try:
            groups, skipped = find(*self.args, self.report, self.stop.is_set)
            self.state = {"state": "done", "groups": groups, "skipped": skipped}
        except Cancelled:
            self.state = {"state": "cancelled"}
        except Exception as exc:
            print(f"Duplicate search failed: {exc!r}", file=sys.stderr)
            self.state = {"state": "error"}

    def handle(self, action):
        if action == "start":
            self.start()
        elif action == "cancel":
            self.stop.set()
        elif action != "status":
            raise ValueError("Unknown action")
        return self.state
