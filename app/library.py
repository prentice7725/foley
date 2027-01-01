from settings import base, assets, models, source, root
from preferences import legacy_mapping
from analyze import connect, np, base
import csv, json, hashlib

with open(models / "yamnet_class_map.csv", encoding="utf8") as f:
    names = [r[2] for r in list(csv.reader(f))[1:]]
groups = {}


def add(label, *ranges):
    for r in ranges:
        for i in ([r] if isinstance(r, int) else range(r[0], r[1] + 1)):
            groups[i] = label


add("목소리", (0, 35), (61, 66), 249, 250)
add("호흡", (36, 45))
add("발소리", (46, 48))
add("생활음", (49, 60), (356, 381))
add("동물", (67, 131))
add("새", (106, 116))
add("곤충", (121, 126))
add("음악", (132, 276))
add("타악기", (156, 178))
add("종소리", (195, 202), 349, 350, 477, 489)
add("바람", (277, 279))
add("천둥", 280, 281)
add("물", (282, 291), (438, 450), (364, 366))
add("빗소리", (283, 285))
add("불", 292, 293)
add("차량", (294, 336))
add("엔진", (337, 347), 330, 331)
add("문", 348, 351, 352, 353)
add("타격", 354, 454, 455, 459, 460, 461, 462, 465, 488)
add("마찰", 355, (468, 471), 473, 474, 479, 480, 481, 493)
add("경보", (382, 397), (317, 319))
add("기계", (398, 419), 482, 486, 517)
add("폭발", 420, (426, 430))
add("총성", (421, 425))
add("나무", (431, 434))
add("유리", (435, 437))
add("바람 가르는 소리", 452, 453, 466, 467)
add("전자음", 153, 154, 451, 456, 457, 458, 475, 476, 491, 492, 495, 496, 497, 499)
add("파괴", 463, 464, 472)
add("금속", 478, 483, 373, 374)
add("클릭", 485, 401, 402, 378, 380)
add("저음", 487, 490, 510, 516)
add("잔향", 505, 506)
add("잡음", (507, 509), (511, 515))
detail = {
    0: "대화",
    6: "외침",
    11: "비명",
    12: "속삭임",
    13: "웃음",
    19: "울음",
    22: "신음",
    23: "한숨",
    33: "신음",
    34: "기합",
    39: "헐떡임",
    46: "달리기",
    58: "박수",
    64: "군중",
    69: "개",
    74: "으르렁",
    76: "고양이",
    82: "말",
    105: "포효",
    107: "새소리",
    153: "신시사이저",
    286: "시냇물",
    289: "파도",
    293: "타닥임",
    302: "경적",
    320: "오토바이",
    323: "기차",
    333: "헬기",
    347: "가속",
    352: "쾅",
    353: "노크",
    374: "동전",
    390: "사이렌",
    413: "망치",
    422: "기관총",
    426: "불꽃놀이",
    437: "깨짐",
    439: "물 튀김",
    442: "물방울",
    454: "둔탁함",
    461: "찰싹",
    469: "긁힘",
    475: "비프음",
    480: "삐걱임",
    481: "바스락",
    492: "탄성",
}


def classify(scores):
    tags = []
    details = []
    for i, v in scores:
        if i not in groups or v < 0.14:
            continue
        if details and v < details[0][1] * 0.38:
            continue
        label = groups[i]
        if label not in tags:
            tags.append(label)
        details.append([names[i], v, detail.get(i, "")])
        if len(details) >= 4 or len(tags) >= 2:
            break
    return tags or ["판단 보류"], details


class Library:
    def __init__(self, rows):
        self.meta = [None] * len(rows)
        ids = []
        vec = []
        ds = []
        references = base / "references.json"
        refs = legacy_mapping(references)
        seeds = {}
        loc = {(p, s): i for i, (p, s, *_) in enumerate(rows)}
        db = connect()
        for p, s, d, labels, blob, err in db.execute("select p,size,d,labels,vec,err from sounds"):
            i = loc.get((p, s))
            if i is None:
                continue
            if err:
                self.meta[i] = [["무음" if err == "silent" else "분석 실패"], [], 0, False]
                continue
            v = np.frombuffer(blob, "<f4")
            if not np.isfinite(v).all():
                continue
            tags, details = classify(json.loads(labels))
            self.meta[i] = [tags, details, round(d, 4), True]
            if refs:
                key = hashlib.sha256(blob).hexdigest()
                reference = refs.get(key)
                if isinstance(reference, list) and reference and all(
                    isinstance(tag, str) for tag in reference
                ):
                    seeds[len(ids)] = reference
            ids.append(i)
            vec.append(v)
            ds.append(d)
        db.close()
        self.ids = np.array(ids)
        self.at = {i: j for j, i in enumerate(ids)}
        self.ds = np.array(ds)
        if vec:
            self.v = np.stack(vec)
            self.v[:, :1024] *= np.sqrt(0.68)
            self.v[:, 1024:1088] *= np.sqrt(0.21)
            self.v[:, 1088:] *= np.sqrt(0.11)
            if seeds:
                indices = list(seeds)
                similarity = self.v @ self.v[indices].T
                for col, j in enumerate(indices):
                    if self.ds[j] > 0:
                        ratio = np.abs(np.log((self.ds + 0.08) / (self.ds[j] + 0.08)))
                        similarity[:, col] -= 0.045 * np.minimum(3, ratio)
                for k, col in enumerate(similarity.argmax(axis=1)):
                    if similarity[k, col] >= 0.93:
                        kind = "청취 기준음" if k in seeds else "기준음 유사"
                        self.meta[ids[k]].extend([seeds[indices[col]], kind])
            # Remove the library-wide mean so common background features contribute less.
            for part, weight in [
                (slice(0, 1024), 0.45),
                (slice(1024, 1088), 0.45),
                (slice(1088, None), 0.10),
            ]:
                x = self.v[:, part]
                x -= x.mean(axis=0)
                x *= np.sqrt(weight) / np.maximum(1e-6, np.linalg.norm(x, axis=1, keepdims=True))
            for k, i in enumerate(ids):
                profile = vec[k][1088:]
                entry = self.meta[i]
                if len(entry) == 4:
                    entry.extend([[], ""])
                entry.append(
                    np.rint(profile / max(float(profile.max()), 1e-7) * 100).astype(int).tolist()
                )
        self.body = json.dumps(self.meta, ensure_ascii=False, separators=(",", ":")).encode()

    def similar(self, i, focus="all"):
        if i not in self.at:
            return []
        j = self.at[i]
        query = self.v[j].copy()
        w1, w2, w3, penalty = {
            "character": (0.8, 0.15, 0.05, 0.025),
            "spectrum": (0.18, 0.75, 0.07, 0.035),
            "shape": (0.18, 0.12, 0.7, 0.18),
        }.get(focus, (0.45, 0.45, 0.1, 0.08))
        query[:1024] *= w1 / 0.45
        query[1024:1088] *= w2 / 0.45
        query[1088:] *= w3 / 0.1
        score = self.v @ query
        if self.ds[j] > 0:
            ratio = np.abs(np.log((self.ds + 0.08) / (self.ds[j] + 0.08)))
            score -= np.where(self.ds > 0, penalty * np.minimum(3, ratio), 0)
        score[j] = -10
        order = np.argsort(-score)[
            : len(score) - 1 if focus == "hybrid" else min(500, len(score) - 1)
        ]
        return [[int(self.ids[k]), round(float(score[k]), 4)] for k in order]
