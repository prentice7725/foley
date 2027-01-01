from settings import base, assets, models, source, root
from analyze import base, np, os, sys, subprocess, ThreadPoolExecutor, Path, json
import soundfile as sf, soxr


def pcm(p):
    path = source(p)
    try:
        with sf.SoundFile(path) as f:
            r = f.samplerate
            n = len(f)

            def chunk(off, length):
                f.seek(off)
                b = f.read(length, dtype="float32", always_2d=True)
                a = b.mean(1)
                if np.max(abs(a)) < 1e-6:
                    a = b[:, np.argmax(abs(b).max(0))]
                return soxr.resample(a, r, 48000, quality="MQ")

            a = chunk(0, min(n, 10 * r))
            if np.max(abs(a)) < 0.0001 and n > 10 * r:
                for off in range(10 * r, n, 5 * r):
                    candidate = chunk(off, 5 * r)
                    if np.max(abs(candidate)) > np.max(abs(a)):
                        a = candidate
                    if np.max(abs(a)) > 0.005:
                        break
    except Exception:
        a = np.frombuffer(
            subprocess.check_output(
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
                    "10",
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    "-f",
                    "f32le",
                    "-",
                ],
                timeout=50,
                stderr=subprocess.DEVNULL,
            ),
            "<f4",
        )
    peak = np.max(np.abs(a))
    if not np.isfinite(peak) or peak == 0:
        raise ValueError("silent")
    return np.clip(a * (31000 / peak), -32767, 32767).astype("<i2")
