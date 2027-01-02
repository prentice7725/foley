import json, re, sqlite3
from collections import Counter, defaultdict
import numpy as np
from categories import CODES, ROWS, by_name, label, words
from settings import base
from ucs_vectors import vector_path


def vecs(rows):
    db = sqlite3.connect(base / "clap.sqlite")
    blobs = {p: (s, t, b) for p, s, t, b in db.execute("select * from audio")}
    db.close()
    ref = sqlite3.connect(base / "sounds.sqlite")
    times = dict(ref.execute("select p,mtime from sounds"))
    ref.close()
    v = np.zeros((len(rows), 512), "f")
    for i, (p, s, *_) in enumerate(rows):
        if p in blobs and blobs[p][:2] == (s, times.get(p)):
            v[i] = np.frombuffer(blobs[p][2], "<f4")
    return v


def assign(rows, audio):
    catalog = json.loads((base / "catalog.json").read_bytes())
    anchors = np.load(vector_path())
    scores = audio @ anchors.T
    # A production archive label cannot be inferred by listening.
    scores[:, [i for i, r in enumerate(ROWS) if r["Category"] == "ARCHIVED"]] = -1
    families = defaultdict(list)
    for idx, (path, *_) in enumerate(rows):
        stem = re.sub(r"[ _-]*\d+[a-z]?$", "", path.rsplit(".", 1)[0].lower())
        families[stem].append(idx)
    for indices in families.values():
        if 2 <= len(indices) <= 50:
            scores[indices] = 0.78 * scores[indices] + 0.22 * scores[indices].mean(0)
    tokens = defaultdict(set)
    for j, r in enumerate(ROWS):
        for w in set(words(r["Category"] + " " + r["SubCategory"] + " " + r["Synonyms"])):
            if len(w) >= 3:
                tokens[w].add(j)
    result = []
    for i, (p, *_) in enumerate(rows):
        file = p.split("\\")[-1].rsplit(".", 1)[0]
        named = by_name(p, catalog)
        if named[0]:
            result.append(named)
            continue
        name = " ".join(words(file))
        folder = " ".join(
            words(catalog.get(p) or " ".join(k.split(" - ", 1)[-1] for k in p.split("\\")[:-1]))
        )
        v = scores[i]
        original = v.copy()
        for source, factor in [(name, 0.16), (folder, 0.075)]:
            for w in set(source.split()) - {
                "wav",
                "mono",
                "stereo",
                "sounds",
                "sound",
                "pack",
                "effects",
                "sfx",
                "gdc",
                "library",
                "st",
                "series",
                "soundpack",
                "recorded",
                "version",
                "free",
                "fx",
                "game",
                "audio",
                "hd",
            }:
                js = tokens.get(w)
                if js and len(js) < 32:
                    v[list(js)] += factor / (len(js) ** 0.42)
        if not audio[i].any():
            result.append(["", "분석 대기"])
            continue
        j = int(v.argmax())
        src = "목록 + CLAP" if v[j] > original[j] else "CLAP"
        result.append([CODES[j], src] if v[j] >= 0.265 else ["", "판단 보류"])
    return result


if __name__ == "__main__":
    rows = json.loads((base / "index.json").read_bytes())
    a = vecs(rows)
    assignments = assign(rows, a)
    print(len(rows), Counter(m for _, m in assignments))
    out = {
        "categories": [label(r) for r in ROWS],
        "paths": {row[0]: l for row, l in zip(rows, assignments)},
    }
    tmp = base / "ucs.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    tmp.replace(base / "ucs.json")
