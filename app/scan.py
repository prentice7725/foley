"""Fingerprint audio and pack lists without reopening unchanged WAV files."""

import hashlib
import json
import os
import stat
import wave
import sys
from pathlib import Path

from settings import root, base, native, home

FORMATS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aif", ".aiff", ".opus"}


def inventory(directory, prefix=""):
    with os.scandir(directory) as entries:
        ordered = sorted(entries, key=lambda e: e.name)
    for entry in ordered:
        name = entry.name
        if ":" in name or "\\" in name or entry.is_symlink():
            continue
        info = entry.stat(follow_symlinks=False)
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            continue
        if entry.is_dir(follow_symlinks=False):
            if name not in {"__MACOSX", ".git", ".venv"} and os.path.normcase(
                entry.path
            ) != os.path.normcase(native(home)):
                yield from inventory(entry.path, prefix + name + "\\")
        elif entry.is_file(follow_symlinks=False) and not name.startswith("._"):
            # A file can be literally named ".wav", which Path.suffix misses.
            ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if ext in FORMATS or ext in {".csv", ".xls", ".xlsx"}:
                yield prefix + name, info.st_size, info.st_mtime_ns, ext


def fingerprint(entries):
    digest = hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode())
    for script in (Path(__file__), Path(__file__).with_name("catalog.py")):
        digest.update(hashlib.sha256(script.read_bytes()).digest())
    return digest


def scan(force=False):
    entries = list(inventory(native(root)))
    digest = fingerprint(entries)
    stamp = base / "inventory.sha256"
    index = base / "index.json"
    if (
        not force
        and stamp.is_file()
        and stamp.read_bytes() == digest.digest()
        and index.is_file()
        and (base / "catalog.json").is_file()
    ):
        digest.update(index.read_bytes())
        return digest
    items = []
    retry = False
    for relative, size, _, ext in entries:
        if ext not in FORMATS:
            continue
        length = channels = rate = 0
        if ext == ".wav":
            try:
                path = os.path.join(native(root), *relative.split("\\"))
                with wave.open(path) as f:
                    channels, rate = f.getnchannels(), f.getframerate()
                    length = round(f.getnframes() / rate, 4)
            except OSError as exc:
                retry = True
                length = channels = rate = 0
                print(
                    f"Cannot read WAV header, retrying next scan: {relative} ({exc})",
                    file=sys.stderr,
                )
            except (wave.Error, EOFError, ValueError, ZeroDivisionError):
                pass
        items.append([relative, size, length, channels, rate])
    if not items:
        raise SystemExit("No supported audio files. Select another folder.")
    base.mkdir(parents=True, exist_ok=True)
    from catalog import build

    stamp.unlink(missing_ok=True)
    tmp = base / "index.tmp"
    tmp.write_text(json.dumps(items, separators=(",", ":")), encoding="utf8")
    tmp.replace(index)
    build()
    if not retry:
        stamp.write_bytes(digest.digest())
    print(f"{len(items):,} audio files", flush=True)
    digest.update(index.read_bytes())
    return digest


if __name__ == "__main__":
    scan()
