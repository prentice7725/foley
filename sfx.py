"""Local SFX tools. Output is one JSON object per invocation."""

import shutil
import argparse, contextlib, csv, hashlib, json, os, sqlite3, sys, wave
from pathlib import Path

PROJECT = Path(__file__).resolve().parent


def configure(folder):
    global root, base, models
    sys.path.insert(0, str(PROJECT / "app"))
    from home import data_home

    last = data_home() / "last-library.txt"
    folder = (
        folder
        or os.getenv("FOLEY_ROOT")
        or (last.read_text(encoding="utf8") if last.exists() else None)
    )
    if not folder:
        raise ValueError("Index a folder with foley.py first.")
    os.environ["FOLEY_ROOT"] = str(folder)
    import settings

    root, base, models = settings.root, settings.base, settings.models


def agent_config(folder, rows, cache):
    return dict(
        python=sys.executable,
        script=str(PROJECT / "sfx.py"),
        guide=str(PROJECT / "AI_GUIDE.md"),
        folder=str(folder),
        library=asset_id(folder, ["library", 0]),
        ids=[asset_id(folder, r) for r in rows],
        home=os.getenv("FOLEY_HOME") if cache != PROJECT else None,
    )


def read(name, default=None):
    path = base / name
    if path.is_file():
        return json.loads(path.read_bytes())
    if default is None:
        raise ValueError("Missing " + name + ". Index the library first.")
    return default


def asset_id(folder, row):
    data = json.dumps([os.path.normcase(str(folder)), row[0], row[1]], ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()[:20]


def source(row):
    rel, size, *_ = row
    parts = rel.split("\\")
    if any(x in ("", ".", "..") or ":" in x or "/" in x for x in parts):
        raise ValueError("Invalid indexed path")
    path = root.joinpath(*parts).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size != size:
        raise ValueError("Missing or changed asset. Rescan first.")
    return path


def reserved(path):
    """CON, NUL처럼 Windows에서 파일로 만들 수 없는 이름인지 확인한다."""
    if os.name != "nt":
        return False
    # Python 3.13부터 pathlib 대신 os.path의 함수를 쓴다.
    check = getattr(os.path, "isreserved", None)
    return check(path) if check else path.is_reserved()


def output_path(dest, ext):
    p = Path(dest).expanduser()
    if not p.name or p.suffix.lower() != ext or ":" in p.name or reserved(p):
        raise ValueError("Specify an output filename with extension " + ext)
    parent = p.parent.resolve()
    if parent.is_relative_to(root):
        raise ValueError("Choose a destination outside the source library.")
    parent.mkdir(parents=True, exist_ok=True)
    return parent / p.name


def copy_asset(row, dest):
    src = source(row)
    dst = output_path(dest, src.suffix.lower() or src.name.lower())
    digest = hashlib.sha256()
    with src.open("rb") as inp, dst.open("xb") as out:
        for chunk in iter(lambda: inp.read(1024**2), b""):
            out.write(chunk)
            digest.update(chunk)
    return {"file": str(dst), "bytes": dst.stat().st_size, "sha256": digest.hexdigest()}


def clip(row, args):
    src = source(row)
    if not 0 < args.seconds <= 30 or not 0 <= args.start < 1e7:
        raise ValueError("Use 0–30 seconds and a nonnegative start.")
    try:
        import soundfile as sf

        with sf.SoundFile(src) as f:
            rate, channels = f.samplerate, f.channels
            if channels > 8 or rate > 384000:
                raise ValueError("Unsupported preview format")
            if int(args.start * rate) >= len(f):
                raise ValueError("Preview start is outside the audio duration.")
            f.seek(int(args.start * rate))
            raw = bytes(f.buffer_read(int(args.seconds * rate), dtype="int16"))
        width = 2
    except ImportError:
        with wave.open(str(src)) as f:
            rate, channels, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
            if int(args.start * rate) >= f.getnframes():
                raise ValueError("Preview start is outside the audio duration.")
            f.setpos(int(args.start * rate))
            raw = f.readframes(int(args.seconds * rate))
    except RuntimeError:
        import subprocess

        if not shutil.which("ffmpeg"):
            raise ValueError(
                "Cannot decode this format. Install FFmpeg or select another file."
            ) from None
        rate, channels, width = 44100, 2, 2
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-ss",
                str(args.start),
                "-i",
                str(src),
                "-t",
                str(args.seconds),
                "-ac",
                "2",
                "-ar",
                "44100",
                "-f",
                "s16le",
                "-",
            ],
            timeout=40,
        )
    if not raw:
        raise ValueError("No audio in this interval.")
    return rate, channels, width, raw


def preview(row, args):
    dst = output_path(args.out, ".wav")
    rate, channels, width, raw = clip(row, args)
    with dst.open("xb") as file, wave.open(file, "wb") as out:
        out.setparams((channels, width, rate, 0, "NONE", "NONE"))
        out.writeframes(raw)
    return {
        "file": str(dst),
        "start": args.start,
        "seconds": len(raw) / (rate * channels * width),
        "sample_rate": rate,
        "channels": channels,
    }


def compare(args, ids, rows):
    """Create a bounded listening reel without changing source levels."""
    if not 2 <= len(args.ids) <= 8 or not 0 < args.seconds <= 10:
        raise ValueError("Compare 2–8 IDs, up to 10 seconds each.")
    import numpy as np, soxr

    target = 24000
    dst = output_path(args.out, ".wav")
    tracks = []
    data = bytearray()
    for ident in args.ids:
        if ident not in ids:
            raise ValueError("Unknown ID: " + ident)
        row = rows[ids.index(ident)]
        rate, channels, width, raw = clip(row, args)
        if width != 2:
            raise ValueError("Install the AI audio dependencies for compare.")
        samples = np.frombuffer(raw, "<i2").astype("f").reshape(-1, channels) / 32768
        mono = soxr.resample(samples.mean(axis=1), rate, target)
        if not len(mono):
            raise ValueError("Empty clip: " + ident)
        if tracks:
            data.extend(bytes(target))  # half a second of silence

        def db(value):
            return round(float(20 * np.log10(value)), 2) if value > 0 else None

        tracks.append(
            dict(
                id=ident,
                path=row[0],
                start=round(len(data) / (target * 2), 5),
                seconds=round(len(mono) / target, 5),
                peak_dbfs=db(np.abs(samples).max()),
                rms_dbfs=db(np.sqrt(np.mean(samples**2))),
            )
        )
        data.extend(np.clip(mono * 32768, -32768, 32767).astype("<i2").tobytes())
    with dst.open("xb") as file, wave.open(file, "wb") as out:
        out.setparams((1, 2, target, 0, "NONE", "NONE"))
        out.writeframes(data)
    return {"file": str(dst), "tracks": tracks}


def run(args):
    configure(args.folder)
    rows = read("index.json")
    ids = [asset_id(root, row) for row in rows]
    from categories import CODES
    from preferences import collection_name, open_library

    store = open_library(base, rows, CODES, ids)
    records, updated = store.read()
    groups = store.collections()
    picks = {}
    for path, record in records.items():
        code = record.get("review", {}).get("ucs")
        if code or record.get("tags") or record.get("favorite"):
            picks[path] = dict(
                ucs=code, tags=record.get("tags", []), favorite=bool(record.get("favorite"))
            )
    ai = (base / "clap.sqlite").exists() and (base / "ai.ready").exists()
    if args.action == "status":
        return {
            "library": str(root),
            "files": len(rows),
            "ai_index": ai,
            "shared_at": updated,
            "shared_entries": len(picks),
        }
    if args.action == "collections":
        return {"collections": [{"name": g["name"], "files": len(g["paths"])} for g in groups]}
    if args.action == "compare":
        return compare(args, ids, rows)
    if hasattr(args, "id"):
        if args.id not in ids:
            raise ValueError("Unknown ID for this library. Search again.")
        index = ids.index(args.id)
        if args.action == "copy":
            return {"id": args.id, **copy_asset(rows[index], args.out)}
        if args.action == "preview":
            return {"id": args.id, **preview(rows[index], args)}
    catalog = read("catalog.json", {})
    if ai:
        info = read("ucs.json")
        cats = info["paths"]
        categories = info["categories"]
    else:
        from categories import by_name, label, ROWS

        cats = {p: by_name(p, catalog) for p, *_ in rows}
        categories = [label(r) for r in ROWS]
    titles = {id: f"{main} / {sub} · {ko} / {subko}" for id, main, sub, ko, subko in categories}
    events = {}
    if ai:
        db = sqlite3.connect((base / "sounds.sqlite").as_uri() + "?mode=ro", uri=True)
        with contextlib.closing(db):
            events = {
                (p, s): (d, labels, err)
                for p, s, d, labels, err in db.execute("select p,size,d,labels,err from sounds")
            }
        with (models / "yamnet_class_map.csv").open(encoding="utf8") as f:
            names = [r[2] for r in list(csv.reader(f))[1:]]

    def metadata(i):
        p, size, d, c, h = rows[i]
        pick = picks.get(p, {})
        code, evidence = cats.get(p, ["", "미분류"])
        if pick.get("ucs"):
            code, evidence = pick["ucs"], "manual"
        duration, labels, error = events.get((p, size), (0, None, None))
        return dict(
            id=ids[i],
            path=p,
            bytes=size,
            seconds=d or duration or None,
            channels=c or None,
            sample_rate=h or None,
            ucs=code,
            category=titles.get(code),
            evidence=evidence,
            description=catalog.get(p),
            tags=pick.get("tags", []),
            favorite=pick.get("favorite", False),
            collections=[g["name"] for g in groups if p in g["paths"]],
            audio_events=[names[j] for j, v in json.loads(labels or "[]")[:4] if v >= 0.14],
            analysis_error=error,
        )

    if args.action == "inspect":
        item = metadata(index)
        item["source"] = str(source(rows[index]))
        item["auto_ucs"] = cats.get(rows[index][0], [""])[0]
        return item
    if not 1 <= args.limit <= 100:
        raise ValueError("Limit must be 1–100.")
    chosen = None
    if args.collection is not None:
        name = collection_name(args.collection).casefold()
        chosen = next((set(g["paths"]) for g in groups if g["name"].casefold() == name), None)
        if chosen is None:
            raise ValueError("Unknown collection. Run collections to list the names.")
    scores = {}
    if args.action == "similar" or args.semantic:
        if not ai:
            raise ValueError("AI index required. Run AI setup for this folder.")
    if args.action == "similar":
        from library import Library

        scores = dict(Library(rows).similar(index, args.focus))
        order = scores.keys()
    elif args.semantic:
        if not args.query.strip():
            raise ValueError("Provide a search phrase.")
        from retrieval import Search

        effective = {
            row[0]: [picks.get(row[0], {}).get("ucs") or cats.get(row[0], [""])[0]]
            for i, row in enumerate(rows)
        }
        order = Search(rows, effective).query(args.query)["ids"]
    else:
        order = range(len(rows))
    result = []
    for i in order:
        if chosen is not None and rows[i][0] not in chosen:
            continue
        x = metadata(i)
        if args.favorite and not x["favorite"]:
            continue
        if args.ucs and args.ucs.casefold() != x["ucs"].casefold():
            continue
        if args.max_seconds is not None and not (x["seconds"] and x["seconds"] <= args.max_seconds):
            continue
        if args.action == "search" and not args.semantic:
            text = " ".join(
                [
                    x["path"],
                    x["ucs"],
                    x["category"] or "",
                    x["description"] or "",
                    *x["tags"],
                    *x["audio_events"],
                ]
            ).casefold()
            if not all(t in text for t in args.query.casefold().split()):
                continue
        if scores:
            x["similarity"] = scores[i]
        result.append(x)
        if len(result) >= args.limit:
            break
    return {"results": result, "shared_at": updated}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("status")
    actions.add_parser("collections")
    compare_parser = actions.add_parser("compare")
    compare_parser.add_argument("ids", nargs="+")
    compare_parser.add_argument("--seconds", type=float, default=3)
    compare_parser.add_argument("--start", type=float, default=0)
    compare_parser.add_argument("--out", required=True)
    for name in ("search", "similar", "inspect", "preview", "copy"):
        sub = actions.add_parser(name)
        if name == "search":
            sub.add_argument("query", nargs="?", default="")
            sub.add_argument("--semantic", action="store_true")
        else:
            sub.add_argument("id")
        if name in ("search", "similar"):
            sub.add_argument("--limit", type=int, default=5)
            sub.add_argument("--favorite", action="store_true")
            sub.add_argument("--ucs")
            sub.add_argument("--collection")
            sub.add_argument("--max-seconds", type=float)
        if name == "similar":
            sub.add_argument(
                "--focus", choices=["all", "character", "spectrum", "shape"], default="all"
            )
        if name in ("preview", "copy"):
            sub.add_argument("--out", required=True)
        if name == "preview":
            sub.add_argument("--start", type=float, default=0)
            sub.add_argument("--seconds", type=float, default=4)
    args = parser.parse_args()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = run(args)
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    # A lone surrogate becomes \udXXX, which is a valid JSON escape.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
