import json, os, time, sqlite3
from concurrent.futures import ThreadPoolExecutor

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np, onnxruntime as ort
from clap_audio import pcm
from settings import base, models, source


def filters():
    def mel(h):
        return h * 3 / 200 if h < 1000 else 15 + 27 * np.log(h / 1000) / np.log(6.4)

    m = np.linspace(mel(50), mel(14000), 66)
    h = np.where(m < 15, m * 200 / 3, 1000 * 6.4 ** ((m - 15) / 27))
    f = np.arange(513)[:, None] * 48000 / 1024
    return (
        np.maximum(
            0, np.minimum((f - h[:-2]) / (h[1:-1] - h[:-2]), (h[2:] - f) / (h[2:] - h[1:-1]))
        )
        * 2
        / (h[2:] - h[:-2])
    ).astype("f")


fb = filters()
hann = np.hanning(1025)[:-1].astype("f")


def features(a):
    a = a[:480000].astype("f") / 32768
    x = np.pad(np.tile(a, 480000 // len(a)), (0, 480000 % len(a)))
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, 512, mode="reflect"), 1024)[::480]
    power = np.abs(np.fft.rfft(frames * hann)) ** 2
    return 10 * np.log10(np.maximum(power @ fb, 1e-10))


def session(batch):
    opts = ort.SessionOptions()
    opts.enable_mem_pattern = False
    opts.intra_op_num_threads = 4
    opts.log_severity_level = 3
    for k, v in zip(["audio_batch_size", "num_channels", "height", "width"], [batch, 1, 1001, 64]):
        opts.add_free_dimension_override_by_name(k, v)
    providers = (
        ["DmlExecutionProvider", "CPUExecutionProvider"]
        if "DmlExecutionProvider" in ort.get_available_providers()
        else ["CPUExecutionProvider"]
    )
    return ort.InferenceSession(str(models / "audio_model.onnx"), opts, providers=providers)


def main():
    rows = json.loads((base / "index.json").read_bytes())
    db = sqlite3.connect(base / "clap.sqlite", timeout=60)
    db.execute(
        "create table if not exists audio(path text primary key,size integer,mtime integer,vec blob)"
    )
    done = {p: (s, t) for p, s, t in db.execute("select path,size,mtime from audio")}
    failed = []
    batch = 8

    def prepare(pair):
        i, (p, s, *_) = pair
        try:
            path = source(p)
            t = os.stat(path).st_mtime_ns
            if done.get(p) == (s, t):
                return
            a = pcm(p)
            return p, s, t, features(a)
        except Exception as e:
            failed.append((p, str(e)))
            print("error", i, str(e)[:100], flush=True)

    model = None
    start = time.time()
    with ThreadPoolExecutor(3) as pool:
        for offset in range(0, len(rows), 128):
            block = list(enumerate(rows[offset : offset + 128], offset))
            pending = []
            for j, item in enumerate(pool.map(prepare, block)):
                if item:
                    pending.append(item)
                if not pending or len(pending) < batch and j + 1 < len(block):
                    continue
                if model is None:
                    model = session(batch)
                    print(model.get_providers(), flush=True)
                data = np.stack(
                    [r[3] for r in pending] + [pending[-1][3]] * (batch - len(pending))
                )[:, None]
                v = model.run(None, {"input_features": data})[0]
                v /= np.linalg.norm(v, axis=1, keepdims=True)
                assert np.isfinite(v).all()
                db.executemany(
                    "insert or replace into audio values(?,?,?,?)",
                    [(p, s, t, x.astype("<f4").tobytes()) for (p, s, t, _), x in zip(pending, v)],
                )
                db.commit()
                pending.clear()
            print(offset + len(block), round(time.time() - start, 2), flush=True)
    db.close()
    print("CLAP: %d/%d indexed, %d failed" % (len(rows) - len(failed), len(rows), len(failed)))
    (base / "clap_errors.json").write_text(
        json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf8"
    )


if __name__ == "__main__":
    main()
