"""Independent CLAP checks and local example-based classification."""

import numpy as np


def conflicts(audio, anchors, categories, items):
    """Return sparse audio suggestions, suppressing marginal and same-family disagreements."""
    ids = {row[0]: i for i, row in enumerate(categories)}
    result = {}
    for start in range(0, len(audio), 512):
        scores = audio[start : start + 512] @ anchors.T
        for j, (_, group, *_) in enumerate(categories):
            if group == "ARCHIVED":
                scores[:, j] = -1
        for offset, row in enumerate(scores):
            i = start + offset
            current, evidence = items[i]
            best = int(row.argmax())
            # Publisher CatIDs carry more weight than inferred filenames.
            threshold = 0.52 if evidence == "CatID" else 0.46
            if row[best] < threshold or current == categories[best][0]:
                continue
            if row[best] - np.partition(row, -2)[-2] < 0.055:
                continue
            if current in ids:
                prev = ids[current]
                if categories[prev][1] == categories[best][1] or row[best] - row[prev] < 0.18:
                    continue
            result[i] = categories[best][0]
    return result


def neighbors(library, engine, index):
    """Use both acoustic character and CLAP. Never extrapolate from a weak match."""
    if index not in library.at or not engine.valid[index]:
        return []
    pos = library.at[index]
    timbre = library.v @ library.v[pos]
    semantic = (engine.audio @ engine.audio[index])[library.ids]
    score = 0.55 * semantic + 0.45 * timbre
    keep = np.flatnonzero((semantic >= 0.70) & (timbre >= 0.52) & (score >= 0.73))
    order = keep[np.argsort(-score[keep])]
    return [[int(library.ids[j]), round(float(score[j]), 4)] for j in order if j != pos][:40]
