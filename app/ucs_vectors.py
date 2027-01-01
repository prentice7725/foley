from settings import base, assets, models, source, root
from semantic import Text, norm, base, np, csv, json


def taxonomy():
    with (assets / "ucs.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


if __name__ == "__main__":
    t = Text()
    rows = taxonomy()
    v = []
    for i, r in enumerate(rows):
        title = r["Category"] + " " + r["SubCategory"]
        explain = r["Explanations"].split("See also")[0].split(".")[0][:150]
        v.append(norm(t.embed("the sound of " + title) + t.embed(title + ". " + explain)))
        if i % 100 == 0:
            print(i, flush=True)
    np.save(models / "ucs.npy", np.stack(v))
