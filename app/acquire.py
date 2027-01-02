"""라이브러리에 없는 소리를 구한다. 무료는 Openverse에서 찾고 유료는 ElevenLabs로 만든다.

외부로 보내는 것은 영어 소리 설명과 길이뿐이다. 후보는 라이브러리 밖에 받아 두고,
사용자가 고른 것만 keep()이 라이브러리에 더한다. 키는 환경 변수로만 읽고 기록하지 않는다.
"""

import csv, hashlib, http.client, io, json, math, os, re, unicodedata
import urllib.error, urllib.parse, urllib.request
from datetime import date
from pathlib import Path

OPENVERSE = "https://api.openverse.org/v1/"
ELEVENLABS = "https://api.elevenlabs.io/v1/sound-generation"
# Openverse가 알려 준 주소라도 이 서버의 https 주소만 내려받는다.
MEDIA_HOSTS = {"cdn.freesound.org"}
MODEL = "eleven_text_to_sound_v3"
CREDITS_PER_SECOND = 40  # 2026년 12월 ElevenLabs 문서 기준
USD_PER_MINUTE = 0.12
MAX_BYTES = 40 * 1024**2
MANIFEST = "candidates.json"
TRACKLIST = "tracklist.csv"
FOLDERS = {"openverse": "Openverse", "elevenlabs": "AI 생성"}
COLUMNS = ["파일", "설명", "출처", "만든 사람", "라이선스", "출처 표시", "페이지", "날짜", "검색어"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """키가 다른 서버로 넘어가거나 허용하지 않은 주소에서 받지 않도록 이동을 거부한다."""

    def redirect_request(self, *args):
        return None


def request(url, data=None, headers=None, limit=MAX_BYTES, timeout=60):
    opener = urllib.request.build_opener(NoRedirect)
    query = urllib.request.Request(
        url, data=data, headers={"User-Agent": "SoriDepot/1.0", **(headers or {})}
    )
    try:
        with opener.open(query, timeout=timeout) as response:
            body = response.read(limit + 1)
            headers = response.headers
    except http.client.HTTPException as exc:
        raise ConnectionError(str(exc)) from None  # 전송이 중간에 끊긴 경우
    if len(body) > limit:
        raise ValueError("The response is too large.")
    return body, headers


def failure(service, exc):
    """서버 응답 본문에는 무엇이든 들어올 수 있으므로 상태 코드만 설명한다."""
    if isinstance(exc, urllib.error.HTTPError):
        hints = {
            401: "The key was rejected or the plan does not allow this.",
            402: "The account needs more credits or a paid plan.",
            403: "The key has no permission for this, or the network blocks the site.",
            422: "The description or length was not accepted.",
            429: "The usage limit is reached. Try again later.",
        }
        text = f"{service} answered {exc.code}. {hints.get(exc.code, 'Try again later.')}"
        wait = exc.headers.get("Retry-After", "")
        if exc.code == 429 and wait.isdigit():
            text += f" Available in about {math.ceil(int(wait) / 60)} minutes."
        if exc.code == 429 and service == "Openverse" and not keys()["openverse"]:
            text += " A registered Openverse app allows more searches."
        return text
    return f"Cannot reach {service}. Check the network or sandbox permission."


def keys():
    """키가 설정됐는지만 알리고 값은 돌려주지 않는다."""
    return {
        "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY", "").strip()),
        "openverse": bool(
            os.environ.get("OPENVERSE_CLIENT_ID", "").strip()
            and os.environ.get("OPENVERSE_CLIENT_SECRET", "").strip()
        ),
    }


def describe(text):
    text = " ".join(text.split())
    if not 0 < len(text) <= 200 or not re.search("[a-zA-Z]", text) or not text.isprintable():
        raise ValueError("Describe the sound in English, up to 200 characters.")
    return text


def extension(data):
    """확장자나 서버의 설명 대신 파일 앞부분으로 오디오 형식을 확인한다."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:4] == b"OggS":
        return ".ogg"
    if data[:4] == b"fLaC":
        return ".flac"
    if data[:3] == b"ID3" or len(data) > 2 and data[0] == 0xFF and data[1] & 0xE6 == 0xE2:
        return ".mp3"
    raise ValueError("The response is not a supported audio file.")


def filename(text, tag, ext):
    """검색에 쓰이도록 영어 단어를 살리고 Windows에서도 안전한 파일명을 만든다."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\.(wav|mp3|ogg|flac|aiff?|m4a)$", "", text.strip(), flags=re.I)
    text = " ".join(re.sub(r"[^\w\-]+|_+", " ", text).split())[:60].strip(" -")
    return f"{text or 'sound'} {tag}{ext}"


def candidate_folder(out, root):
    folder = Path(out).expanduser().resolve()
    if folder.is_relative_to(root):
        raise ValueError("Choose a candidate folder outside the source library.")
    folder.mkdir(parents=True, exist_ok=True)
    load_manifest(folder)
    return folder


def load_manifest(folder):
    path = folder / MANIFEST
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_bytes())
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ValueError("Unreadable " + MANIFEST + ". Use another folder.")
    return data


def store(folder, name, data, record):
    """후보 파일을 쓰고 출처를 적어 둔다. 같은 후보를 다시 받으면 기존 파일을 쓴다."""
    record = dict(record, sha256=hashlib.sha256(data).hexdigest())
    path = folder / name
    try:
        with path.open("xb") as f:
            f.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError("A different file already exists: " + name) from None
    manifest = load_manifest(folder)
    manifest[name] = record
    replace(folder / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1).encode())
    return path


def replace(path, data):
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def openverse_headers():
    """등록한 앱이 있으면 토큰을 받아 하루 검색 한도를 늘린다."""
    if not keys()["openverse"]:
        return {}
    body = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": os.environ["OPENVERSE_CLIENT_ID"].strip(),
            "client_secret": os.environ["OPENVERSE_CLIENT_SECRET"].strip(),
        }
    ).encode()
    data, _ = request(OPENVERSE + "auth_tokens/token/", body, limit=1024**2)
    return {"Authorization": "Bearer " + json.loads(data)["access_token"]}


def web(args, root):
    """Openverse에서 Freesound의 CC0 소리를 찾아 들어 볼 후보를 받는다."""
    text = describe(args.query)
    if not 1 <= args.limit <= 8:
        raise ValueError("Limit must be 1–8.")
    if not 0 <= args.min_seconds < args.max_seconds <= 600:
        raise ValueError("Use a length range within 0–600 seconds.")
    folder = candidate_folder(args.out, root)
    licenses = ["cc0", "by"] if args.allow_credit else ["cc0"]
    url = OPENVERSE + "audio/?"
    url += urllib.parse.urlencode(
        {"q": text, "license": ",".join(licenses), "source": "freesound", "page_size": 20}
    )
    try:
        body, headers = request(url, headers=openverse_headers(), limit=8 * 1024**2)
    except OSError as exc:
        raise ValueError(failure("Openverse", exc)) from None
    left = headers.get("X-RateLimit-Available-anon_search")
    found, skipped = [], 0
    for item in json.loads(body)["results"]:
        if len(found) >= args.limit:
            break
        seconds = (item.get("duration") or 0) / 1000
        link = urllib.parse.urlsplit(item.get("url") or "")
        if (
            item.get("license") not in licenses
            or item.get("mature")
            or not args.min_seconds <= seconds <= args.max_seconds
            or link.scheme != "https"
            or link.netloc not in MEDIA_HOSTS
        ):
            continue
        try:
            data, _ = request(item["url"])
            ext = extension(data)
        except (OSError, ValueError):
            skipped += 1
            continue
        title = str(item.get("title") or text)
        page = str(item.get("foreign_landing_url") or "")
        number = re.search(r"/sounds/(\d+)", page)
        tag = "FS" + number[1] if number else hashlib.sha256(data).hexdigest()[:8]
        version = " " + str(item.get("license_version") or "")
        record = {
            "source": "openverse",
            "title": title,
            "prompt": text,
            "creator": str(item.get("creator") or ""),
            "license": {"cc0": "CC0", "by": "CC BY"}[item["license"]] + version.rstrip(),
            # CC0도 출처를 적어 두되, 꼭 표시해야 하는 것은 CC BY뿐이다.
            "credit": str(item.get("attribution") or "") if item["license"] == "by" else "",
            "page": page,
            "date": date.today().isoformat(),
        }
        path = store(folder, filename(title, tag, ext), data, record)
        original = next(iter(item.get("alt_files") or []), {})
        found.append(
            dict(
                file=str(path),
                seconds=round(seconds, 2),
                title=title,
                creator=record["creator"],
                license=record["license"],
                credit_required=item["license"] == "by",
                page=page,
                original_format=original.get("filetype"),
            )
        )
    return {
        "candidates": found,
        "download_failures": skipped,
        "searches_left_today": int(left) if left and left.isdigit() else None,
    }


def generate(args, root):
    """ElevenLabs로 소리를 만든다. 승인한 크레딧을 받기 전에는 계획만 돌려준다."""
    text = describe(args.prompt)
    if not 0.5 <= args.seconds <= 30 or not 1 <= args.takes <= 4:
        raise ValueError("Use 0.5–30 seconds and 1–4 takes.")
    total = args.seconds * args.takes
    credits = math.ceil(total * CREDITS_PER_SECOND)
    plan = {
        "prompt": text,
        "seconds": args.seconds,
        "takes": args.takes,
        "loop": args.loop,
        "model": MODEL,
        "estimated_credits": credits,
        "estimated_usd": round(total / 60 * USD_PER_MINUTE, 4),
        "key_ready": keys()["elevenlabs"],
    }
    if args.approve_credits is None:
        return {"generated": False, "plan": plan}
    if args.approve_credits < credits:
        raise ValueError(f"This needs about {credits} credits, more than the approved amount.")
    if not plan["key_ready"]:
        raise ValueError("Set the ELEVENLABS_API_KEY environment variable first.")
    folder = candidate_folder(args.out, root)
    body = json.dumps(
        {
            "text": text,
            "model_id": MODEL,
            "duration_seconds": args.seconds,
            "loop": args.loop,
        }
    ).encode()
    headers = {
        "xi-api-key": os.environ["ELEVENLABS_API_KEY"].strip(),
        "Content-Type": "application/json",
    }
    found, error = [], None
    for _ in range(args.takes):
        try:
            data, _ = request(ELEVENLABS, body, headers, timeout=180)
            ext = extension(data)
        except OSError as exc:
            error = failure("ElevenLabs", exc)
        except ValueError as exc:
            error = str(exc)
        if error:
            # 앞서 만든 소리는 이미 크레딧을 썼으므로 버리지 않고 돌려준다.
            if not found:
                raise ValueError(error)
            break
        tag = "AI " + hashlib.sha256(data).hexdigest()[:6]
        record = {
            "source": "elevenlabs",
            "title": text,
            "prompt": text,
            "creator": f"ElevenLabs {MODEL}",
            "license": "AI 생성, ElevenLabs 약관 적용",
            "credit": "",
            "page": "https://elevenlabs.io/creative-terms",
            "date": date.today().isoformat(),
        }
        path = store(folder, filename(text, tag, ext), data, record)
        found.append({"file": str(path), "seconds": args.seconds})
    return {"generated": True, "plan": plan, "candidates": found, "stopped": error}


def cell(value):
    """Excel이 수식으로 읽는 글자로 시작하지 않게 한다."""
    value = " ".join(str(value).split())
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def keep(files, root):
    """고른 후보를 라이브러리의 전용 폴더에 더하고 상대 경로를 돌려준다."""
    from catalog import decode_text
    from settings import native

    chosen = []
    for value in dict.fromkeys(files):
        path = Path(value).expanduser().resolve()
        record = load_manifest(path.parent).get(path.name)
        if not isinstance(record, dict) or record.get("source") not in FOLDERS:
            raise ValueError("Not a candidate from web or generate: " + path.name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != record.get("sha256"):
            raise ValueError("The candidate changed after download: " + path.name)
        target = root / FOLDERS[record["source"]]
        if target.resolve() != target:
            raise ValueError("The library folder is a link: " + target.name)
        dst = Path(native(target / path.name))
        if dst.exists() and dst.read_bytes() != data:
            raise ValueError("A different file already exists in the library: " + path.name)
        chosen.append((target, dst, path.name, data, record))
    # 모두 확인한 다음에 쓴다.
    for target, dst, name, data, record in chosen:
        target.mkdir(exist_ok=True)
        sheet = target / TRACKLIST
        text = decode_text(sheet.read_bytes()) if sheet.is_file() else ""
        rows = list(csv.reader(io.StringIO(text))) or [COLUMNS]
        if not any(row and row[0] == name for row in rows):
            title, prompt = record["title"], record["prompt"]
            rows.append(
                [name]
                + [
                    cell(x)
                    for x in (
                        title if title == prompt else f"{title} ({prompt})",
                        "ElevenLabs" if record["source"] == "elevenlabs" else "Freesound",
                        record["creator"],
                        record["license"],
                        record["credit"],
                        record["page"],
                        record["date"],
                        prompt,
                    )
                ]
            )
            out = io.StringIO()
            csv.writer(out).writerows(rows)
            # 이 파일은 효과음 팩의 설명 목록으로도 읽히므로 검색어로 다시 찾을 수 있다.
            replace(sheet, out.getvalue().encode("utf-8-sig"))
        if not dst.exists():
            with dst.open("xb") as f:
                f.write(data)
    return [f"{target.name}\\{name}" for target, _, name, _, _ in chosen]
