from settings import base, assets, models, source, root

"""Read local publisher lists as data only. Match unique basenames inside each pack."""
import csv, io, json, zipfile, re, collections, unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET


def read_list(f):
    if not zipfile.is_zipfile(f):
        raw = f.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        yield from csv.reader(io.StringIO(text))
        return
    with zipfile.ZipFile(f) as z:
        strings = (
            ["".join(c.itertext()) for c in ET.fromstring(z.read("xl/sharedStrings.xml"))]
            if "xl/sharedStrings.xml" in z.namelist()
            else []
        )
        for path in z.namelist():
            if not re.fullmatch("xl/worksheets/sheet[0-9]+[.]xml", path):
                continue
            for row in ET.fromstring(z.read(path)).find("{*}sheetData"):
                record = [""] * 3
                for c in row:
                    k = c.get("r", "")[:1]
                    if k not in ("A", "B", "C"):
                        continue
                    record[ord(k) - 65] = (
                        strings[int(c.findtext("{*}v"))]
                        if c.get("t") == "s"
                        else "".join(c.itertext())
                    )
                yield record


def key(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold())


def build():
    rows = json.loads((base / "index.json").read_bytes())
    catalog = {}
    for pack in sorted({p.split("\\")[0] if "\\" in p else "" for p, *_ in rows}):
        mapping = collections.defaultdict(set)
        for f in (root / pack).glob("*"):
            if f.suffix.lower() not in (".csv", ".xls", ".xlsx") or not re.search(
                "tracklist|file ?list", f.name, re.I
            ):
                continue
            try:
                for row in read_list(f):
                    if len(row) < 2 or not row[0].strip().lower().endswith(
                        (".wav", ".aif", ".ogg", ".mp3", ".m4a")
                    ):
                        continue
                    if row[1].strip():
                        mapping[key(row[0])].add(row[1].strip())
            except Exception as e:
                print(f.name, e)
        if not mapping:
            continue
        matched = 0
        for p, *_ in rows:
            if (p.split("\\")[0] if "\\" in p else "") != pack:
                continue
            names = mapping[key(p.split("\\")[-1])]
            if len(names) == 1:
                catalog[p] = next(iter(names))
                matched += 1
        print(pack, matched)
    dst = base / "catalog.json"
    dst.with_suffix(".tmp").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf8")
    dst.with_suffix(".tmp").replace(dst)
    print("Total", len(catalog))


if __name__ == "__main__":
    build()
