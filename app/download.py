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


def install():
    manifest = json.loads((assets / "models.json").read_bytes())
    print(
        "Model download: %.0f MiB total (already verified files are skipped)"
        % (sum(r["size"] for r in manifest.values()) / 2**20),
        flush=True,
    )
    for name, info in manifest.items():
        dst = models / name
        if valid(dst, info):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        print("Downloading", name, flush=True)
        temp = dst.with_name(dst.name + ".part")
        with urllib.request.urlopen(info["url"], timeout=120) as response, temp.open("wb") as f:
            shutil.copyfileobj(response, f, 1024**2)
        if not valid(temp, info):
            raise RuntimeError("Checksum mismatch: " + name)
        temp.replace(dst)
    print("Model verification passed.")


if __name__ == "__main__":
    install()
