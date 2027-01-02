"""Fetch only the weights listed in the release manifest."""

import hashlib, json, urllib.request, shutil
from settings import assets, models


def valid(path, info):
    if not path.exists() or path.stat().st_size != info["size"]:
        return False
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest() == info["sha256"]


def signature(path, info):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns, info["sha256"]]


def load_verified(path):
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def install(force=False):
    """force가 아니면 검증한 뒤 크기와 수정 시각이 그대로인 모델의 해시 계산을 생략한다."""
    record = models / "verified.json"
    verified = {} if force else load_verified(record)
    current = {}
    manifest = json.loads((assets / "models.json").read_bytes())
    print(
        "Model download: %.0f MiB total (already verified files are skipped)"
        % (sum(r["size"] for r in manifest.values()) / 2**20),
        flush=True,
    )
    for name, info in manifest.items():
        dst = models / name
        if dst.is_file() and verified.get(name) == signature(dst, info):
            current[name] = verified[name]
            continue
        if valid(dst, info):
            current[name] = signature(dst, info)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        print("Downloading", name, flush=True)
        temp = dst.with_name(dst.name + ".part")
        with urllib.request.urlopen(info["url"], timeout=120) as response, temp.open("wb") as f:
            shutil.copyfileobj(response, f, 1024**2)
        if not valid(temp, info):
            raise RuntimeError("Checksum mismatch: " + name)
        temp.replace(dst)
        current[name] = signature(dst, info)
    if current != verified:
        temp = record.with_name("verified.tmp")
        temp.write_text(json.dumps(current), encoding="utf8")
        temp.replace(record)
    print("Model verification passed.")


if __name__ == "__main__":
    install()
