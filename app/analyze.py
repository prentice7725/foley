from settings import base, assets, models, source, root
import os, sys, json, sqlite3, time, subprocess, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np


def connect():
    db = sqlite3.connect(base / "sounds.sqlite", timeout=30)
    db.execute(
        "create table if not exists sounds(p text primary key,size integer,mtime integer,d real,labels text,vec blob,err text)"
    )
    return db


def decode(path):
    import soundfile as sf, soxr

    try:
        with sf.SoundFile(path) as f:
            r = f.samplerate
            n = len(f)
            d = n / r
            chunks = []
            for offset in ([0] if d <= 9 else [0, (n - 3 * r) // 2, n - 3 * r]):
                f.seek(offset)
                a = f.read(min(n, 3 * r if d > 9 else n), dtype="float32", always_2d=True).mean(
                    axis=1
                )
                chunks.append(soxr.resample(a, r, 16000, quality="LQ"))
            return np.concatenate(chunks), d
    except Exception:
        b = subprocess.check_output(
            [
                "ffmpeg",
                "-protocol_whitelist",
                "file,pipe",
                "-v",
                "error",
                "-nostdin",
                "-i",
                path,
                "-t",
                "9",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "-",
            ],
            timeout=40,
            stderr=subprocess.DEVNULL,
        )
        a = np.frombuffer(b, "<f4")
        return a, len(a) / 16000 if len(a) < 144000 else 0


def strongest(path):
    import soundfile as sf, soxr

    with sf.SoundFile(path) as f:
        best = 0
        clip = None
        while f.tell() < len(f):
            b = f.read(f.samplerate * 3, dtype="float32", always_2d=True)
            if not b.size:
                break
            magnitudes = np.max(np.abs(b), axis=0)
            j = int(magnitudes.argmax())
            if magnitudes[j] > best:
                best = magnitudes[j]
                clip = b[:, j].copy()
        if clip is None:
            return np.zeros(1, np.float32)
        return soxr.resample(clip, f.samplerate, 16000, quality="LQ")


def unit(x):
    return x / max(float(np.linalg.norm(x)), 1e-7)


def analyze(row):
    p, s, *_ = row
    path = source(p)
    t = 0
    try:
        t = os.stat(path).st_mtime_ns
        if done.get(p) == (s, t):
            return
        a, d = decode(path)
        peak = np.max(np.abs(a))
        if peak < 1e-7:
            a = strongest(path)
            peak = np.max(np.abs(a))
        if not np.isfinite(peak) or peak < 1e-7:
            raise ValueError("silent")
        a = a * (0.85 / peak)
        if len(a) < 15600:
            a = (
                np.pad(a, (640, 15600 - len(a) - 640))
                if len(a) <= 14960
                else np.pad(a, (0, 15600 - len(a)))
            )
        scores, emb, mel = model.run(None, {"waveform": a})
        weights = np.clip(1 - scores[:, 494], 0.05, 1)
        score = scores.max(0) * 0.4 + np.average(scores, axis=0, weights=weights) * 0.6
        labels = [(int(i), round(float(score[i]), 5)) for i in score.argsort()[::-1][:16]]
        avg = unit(np.average(emb, axis=0, weights=weights))
        energy = np.exp(mel)
        spectrum = unit(np.sqrt(energy.mean(0)))
        env = np.sqrt(energy.mean(1))
        shape = unit(np.interp(np.linspace(0, len(env) - 1, 32), np.arange(len(env)), env))
        vec = np.concatenate([avg, spectrum, shape]).astype("<f4")
        return p, s, t, d, json.dumps(labels), vec.tobytes(), None
    except Exception as e:
        return p, s, t, 0, "[]", None, str(e)


if __name__ == "__main__":
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    model = ort.InferenceSession(
        str(models / "yamnet.onnx"), opts, providers=["CPUExecutionProvider"]
    )
    db = connect()
    db.execute("pragma journal_mode=WAL")
    done = {
        p: (s, t) for p, s, t in db.execute("select p,size,mtime from sounds where err is null")
    }
    rows = json.loads((base / "index.json").read_bytes())
    if "--retry" in sys.argv:
        failed = {p for p, in db.execute("select p from sounds where err is not null")}
        rows = [row for row in rows if row[0] in failed]
    start = time.time()
    with ThreadPoolExecutor(5) as pool:
        for i, res in enumerate(pool.map(analyze, rows), 1):
            if res:
                db.execute("insert or replace into sounds values(?,?,?,?,?,?,?)", res)
            if i % 40 == 0 or "--retry" in sys.argv:
                db.commit()
            if i % 500 == 0:
                print(f"{i}/{len(rows)} - {time.time()-start:.1f}s", flush=True)
    db.commit()
    print(db.execute("select count(*),count(err) from sounds").fetchone(), flush=True)
