"""Cache text embeddings by the exact taxonomy, prompt and model version."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile

from settings import assets, models


def vector_path():
    key = hashlib.sha256()
    for path in (
        assets / "ucs.csv",
        assets / "models.json",
        Path(__file__),
        Path(__file__).with_name("semantic.py"),
    ):
        key.update(hashlib.sha256(path.read_bytes()).digest())
    return models / f"ucs-{key.hexdigest()}.npy"


def build():
    from categories import taxonomy
    from semantic import Text, norm, np

    destination = vector_path()
    t = Text()
    vectors = []
    for i, r in enumerate(taxonomy()):
        title = r["Category"] + " " + r["SubCategory"]
        explain = r["Explanations"].split("See also")[0].split(".")[0][:150]
        vectors.append(norm(t.embed("the sound of " + title) + t.embed(title + ". " + explain)))
        if i % 100 == 0:
            print(i, flush=True)
    with NamedTemporaryFile(dir=models, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with path.open("wb") as f:
            np.save(f, np.stack(vectors))
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    build()
