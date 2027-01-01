"""Scan supported audio, skipping symlinks, junctions and metadata sidecars."""

from settings import root, base, source, native, home
from pathlib import Path
import hashlib, json, os, stat, wave

FORMATS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aif", ".aiff", ".opus"}


def linked(p):
    return os.path.islink(p) or bool(
        getattr(os.lstat(p), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def scan():
    items = []
    digest = hashlib.sha256()

    def fail(e):
        raise e

    for directory, dirs, files in os.walk(native(root), onerror=fail):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in {"__MACOSX", ".git", ".venv"}
            and not linked(os.path.join(directory, d))
            and os.path.normcase(os.path.join(directory, d)) != os.path.normcase(native(home))
        )
        for name in sorted(files):
            if name.startswith("._") or Path(name).suffix.lower() not in FORMATS:
                continue
            path = os.path.join(directory, name)
            if linked(path) or not os.path.isfile(path):
                continue
            parts = Path(os.path.relpath(path, native(root))).parts
            if any(":" in p or "\\" in p for p in parts):
                continue
            relative = "\\".join(parts)
            length = channels = rate = 0
            if name.lower().endswith(".wav"):
                try:
                    with wave.open(path) as f:
                        channels, rate = f.getnchannels(), f.getframerate()
                        length = round(f.getnframes() / rate, 4)
                except (wave.Error, EOFError, ValueError, ZeroDivisionError):
                    pass
            info = os.stat(path)
            digest.update(str(info.st_mtime_ns).encode() + b";")
            items.append([relative, info.st_size, length, channels, rate])
    if not items:
        raise SystemExit("No supported audio files. Select another folder.")
    base.mkdir(parents=True, exist_ok=True)
    tmp = base / "index.tmp"
    tmp.write_text(json.dumps(items, separators=(",", ":")), encoding="utf8")
    tmp.replace(base / "index.json")
    print(f"{len(items):,} audio files", flush=True)
    digest.update((base / "index.json").read_bytes())
    return digest


if __name__ == "__main__":
    scan()
