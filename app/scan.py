"""Fingerprint audio and pack lists without reopening unchanged WAV files."""

import hashlib
import json
import os
import stat
import struct
import wave
import sys
from pathlib import Path

from settings import root, base, native, home

FORMATS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aif", ".aiff", ".opus"}


def inventory(directory, prefix=""):
    try:
        with os.scandir(directory) as entries:
            ordered = sorted(entries, key=lambda e: e.name)
    except OSError as exc:
        if not prefix:
            raise
        # 시스템 폴더처럼 접근할 수 없는 하위 폴더 때문에 전체 스캔을 멈추지 않는다.
        print(f"Skipping unreadable folder: {prefix} ({exc})", file=sys.stderr)
        return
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


def riff_info(path):
    """wave 모듈이 거부하는 float, 확장형 WAV의 길이, 채널 수, 샘플레이트를 읽는다."""
    with open(path, "rb") as f:
        total = os.fstat(f.fileno()).st_size
        riff, _, kind = struct.unpack("<4sI4s", f.read(12))
        if riff != b"RIFF" or kind != b"WAVE":
            raise ValueError("Not a WAV file")
        layout = None
        while True:
            name, size = struct.unpack("<4sI", f.read(8))
            start = f.tell()
            if name == b"fmt ":
                body = f.read(min(size, 40))
                tag, channels, rate, _, align, _ = struct.unpack_from("<HHIIHH", body)
                if tag == 0xFFFE:
                    (tag,) = struct.unpack_from("<H", body, 24)
                # 압축 형식은 블록 크기로 길이를 계산할 수 없다.
                if tag not in (1, 3, 6, 7):
                    raise ValueError("Compressed WAV")
                layout = channels, rate, align
            elif name == b"data":
                if layout is None:
                    raise ValueError("Missing format")
                channels, rate, align = layout
                frames = min(size, total - start) // align
                return round(frames / rate, 4), channels, rate
            f.seek(start + size + size % 2)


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
                try:
                    with wave.open(path) as f:
                        channels, rate = f.getnchannels(), f.getframerate()
                        length = round(f.getnframes() / rate, 4)
                except wave.Error:
                    length, channels, rate = riff_info(path)
            except OSError as exc:
                retry = True
                length = channels = rate = 0
                print(
                    f"Cannot read WAV header, retrying next scan: {relative} ({exc})",
                    file=sys.stderr,
                )
            except (struct.error, EOFError, ValueError, ZeroDivisionError):
                length = channels = rate = 0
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
