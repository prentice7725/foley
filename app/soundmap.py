from settings import base, assets, models, source, root

"""Generate the interactive map from the existing audio indexes. No source decoding."""
import os, sys, json, hashlib
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "6"
os.environ["OPENBLAS_NUM_THREADS"] = "4"
from ucs import vecs, np
from library import Library


def build():
    rows = json.loads((base / "index.json").read_bytes())
    audio = vecs(rows)
    lib = Library(rows)
    if not len(lib.ids):
        raise RuntimeError("No indexed sounds. Check audio formats and FFmpeg.")
    ids = lib.ids
    x = np.concatenate((np.sqrt(0.62) * audio[ids], np.sqrt(0.38) * lib.v), axis=1).astype("f")
    digest = hashlib.sha256(x.tobytes()).hexdigest()
    target = base / "map.json"
    if target.exists():
        cached = json.loads(target.read_bytes())
        if cached.get("digest") == digest and cached.get("files") == [rows[i][0] for i in ids]:
            print("Map is up to date")
            return
    from sklearn.manifold import TSNE
    from sklearn.decomposition import PCA
    from scipy.spatial import cKDTree

    print(len(ids), "sounds", flush=True)
    if len(ids) > 4 and np.any(x != x[0]):
        xy = TSNE(
            n_components=2,
            init="pca",
            perplexity=min(28, len(ids) - 1),
            metric="euclidean",
            learning_rate="auto",
            max_iter=950,
            angle=0.55,
            verbose=1,
            random_state=42,
            n_jobs=4,
        ).fit_transform(x)
    else:
        xy = np.stack([np.arange(len(ids)), np.zeros(len(ids))], axis=1).astype("f")
    assert np.isfinite(xy).all()
    xy -= xy.min(0)
    xy /= np.maximum(xy.max(0), 0.001)
    # Separate overlapping duplicate encodings without moving distant points.
    cells = {}
    step = 0.0016
    for i, (a, b) in enumerate(xy):
        for j in range(400):
            theta = 2.399963 * j
            u = a + step * np.sqrt(j) * np.cos(theta)
            v = b + step * np.sqrt(j) * np.sin(theta)
            cell = (int(np.floor(u / step)), int(np.floor(v / step)))
            if all(
                (u - h) ** 2 + (v - k) ** 2 > step**2
                for m in range(cell[0] - 1, cell[0] + 2)
                for n in range(cell[1] - 1, cell[1] + 2)
                for h, k in cells.get((m, n), ())
            ):
                break
        cells.setdefault(cell, []).append((u, v))
        xy[i] = u, v
    tmp = target.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(
            dict(
                digest=digest,
                files=[rows[i][0] for i in ids],
                xy=np.rint(xy * 100000).astype(int).tolist(),
            ),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf8",
    )
    tmp.replace(target)
    if len(ids) > 5:
        n = cKDTree(xy).query(xy, k=5)[1][:, 1:]
        print(
            "mean local cosine",
            np.mean([np.sum(x * x[j], axis=1).mean() for j in n.T]),
            "baseline",
            np.mean(np.sum(x * x[np.random.default_rng(9).permutation(len(x))], axis=1)),
        )


if __name__ == "__main__":
    build()
