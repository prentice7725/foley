import csv, json, re
from settings import assets


def taxonomy():
    with (assets / "ucs.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


ROWS = taxonomy()
CODES = [r["CatID"] for r in ROWS]
ID = {s.lower(): i for i, s in enumerate(CODES)}
CATS = list(dict.fromkeys(r["Category"] for r in ROWS))
KOREAN = "공기 항공기 경보 환경음 동물 기록음 비프음 종 새 선박 탄환 만화 도자기 사슬 화학 시계 천 통신 컴퓨터 크리처 군중 디자인음 파괴 흙·모래 문 서랍 전기 장비 폭발 방귀 격투 불 불꽃놀이 폴리 음식·음료 발소리 게임 지열 유리 유혈 총기 경적 인체 얼음 레이저 가죽 액체·진흙 기계 마법 기계장치 금속 모터 움직임 음악 자연재해 사물 종이 플라스틱 비 로봇 암석 밧줄 고무 SF 눈 스포츠 스윙·휙 공구 장난감 기차 UI 식생 차량 목소리 물 무기 날씨 휘파람 바람 창문 날개 나무".split()
assert len(CATS) == len(KOREAN), (len(CATS), len(KOREAN))
KO = dict(zip(CATS, KOREAN))


def words(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return re.findall("[a-z]+", s.lower())


SUBKO = json.loads((assets / "ucs_ko.json").read_bytes())


def label(r):
    return [r["CatID"], r["Category"], r["SubCategory"], KO[r["Category"]], SUBKO[r["SubCategory"]]]


def explicit(name, context):
    def has(s):
        return re.search(r"\b(?:" + s + r")\b", name)

    def anyof(s):
        return re.search(r"\b(?:" + s + r")\b", context)

    if has("amb|ambience|ambiance|ambiences|atmosphere|ambisonic|soundscape"):
        for pattern, amb in [
            ("cave|tunnel|underground|cavern", "AMBUndr"),
            ("forest|woods|woodland", "AMBForst"),
            ("birds?|birdsong", "AMBBird"),
            ("urban|city|downtown", "AMBUrbn"),
            ("street|traffic|roads?", "AMBTraf"),
            ("park", "AMBPark"),
            ("school|classroom", "AMBSchl"),
            ("ocean|beach|seaside|coast|sea", "AMBSea"),
            ("quiet|room|interior", "AMBRoom"),
            ("suburbs?|suburban", "AMBSubn"),
            ("farms?", "AMBFarm"),
            ("office", "AMBOffc"),
            ("insects?|crickets?", "AMBInsc"),
            ("underwater", "AMBUndwtr"),
        ]:
            if has(pattern):
                return amb
    if has("purr|purring") and has("voice|tongue|male|female"):
        return "VOXEfrt"
    if has("meows?|meowing|miaow|moew|purr|purring") or (
        has("cat|kitten") and not anyof("arctic|wild cat|textron")
    ):
        return "ANMLCat"
    if has("dog|puppy|barking|woof"):
        return "ANMLDog"
    if (
        has("footsteps?|footfalls?|footstep|foot steps")
        or anyof("footsteps?|footstep foley")
        and has("walk|run|steps?|jump|walking|running|land|slide|scuff")
    ):
        return "FEETHors" if has("horse") else "FEETCrea" if has("monster|beast") else "FEETHmn"
    if has("swords?|katana|sabre|saber|parry") or anyof("sword attacks"):
        return "WEAPSwrd"
    if has("dagger|knives|knife"):
        return "WEAPKnif"
    if has("arrow"):
        return "WEAPArro"
    if has("bow") and not has("violin|ship|boat"):
        return "WEAPBow"
    if has("armor|armour"):
        return "WEAPArmr"
    if anyof("ui|user interface|interface sounds") or has(
        "button|menu|hover|confirm|cancel|cursor|popup|toggle"
    ):
        return (
            "UIClick"
            if has("click|toggle|button|switch|tap")
            else (
                "UIAlert"
                if has("error|warn|alert|disallow|warning|notification")
                else (
                    "UIGlitch"
                    if has("glitch")
                    else (
                        "UIMvmt"
                        if has("move|swipe|scroll")
                        else "UIBeep" if has("beep|blip|bleep") else "UIMisc"
                    )
                )
            )
        )
    if has("door|doors|gate"):
        for pat, code in [
            ("knock|knocking", "DOORKnck"),
            ("creak|squeak", "DOORCreak"),
            ("car|truck", "VEHDoor"),
            ("sliding|slide", "DOORSlid"),
            ("metal|steel|iron", "DOORMetl"),
            ("wood|wooden", "DOORWood"),
            ("glass", "DOORGlas"),
            ("gate", "DOORGate"),
        ]:
            if has(pat):
                return code
        return "DOORMisc"
    if has("gun|gunshot|rifle|shotgun|pistol") and has(
        "reload|loading|reloading|chamber|unload|magazine|cock"
    ):
        return "GUNMech"
    if has("electric|electromagnetic|emf") and anyof("electromagnetic|emf"):
        return "ELECEmf"
    if has("glass|metal|steel|wood|wooden|ice|plastic|rock|stone"):
        prefix = next(
            pre
            for pat, pre in [
                ("glass", "GLAS"),
                ("metal|steel", "METL"),
                ("wood|wooden", "WOOD"),
                ("ice", "ICE"),
                ("plastic", "PLAS"),
                ("rock|stone", "ROCK"),
            ]
            if has(pat)
        )
        for pat, end in [
            ("shatter|shattering|smash|breaking|breaks?|broken", "Brk"),
            ("hit|hits|drop|dropped|impact|slam|clang|clank|bang|knock|strike|punch", "Impt"),
            ("scratch|scrape|friction|slide|drag|grind", "Fric"),
            ("crash", "Crsh"),
            ("handle|handled|handling", "Hndl"),
        ]:
            if has(pat):
                return prefix + end
    for pat, code in SIMPLE:
        if has(pat):
            return code
    if anyof("voice|voices") and has("attack|hurt|hit|jump|effort|pain|grunt"):
        return "VOXEfrt"
    if has("male|female|voice|vocal") and has(
        "effort|grunt|exertion|yelp|moan|groan|hurt|pain|jumping"
    ):
        return "VOXEfrt"
    if has("female|woman") and anyof("female|voice|vocal|phrase"):
        return "VOXFem"
    if has("male|man") and anyof("male|voice|vocal|phrase"):
        return "VOXMale"
    if has("piano|harpsichord"):
        return "MUSCKeyd"
    if has("synthesizer|synth"):
        return "MUSCSynth"
    if has("ice|metal|wood|wooden|stone|rock|plastic|glass") and has(
        "chunk|block|piece|tube|sheet|bottle|rod|ball|wire"
    ):
        for material, cat in [
            ("ice", "ICEMisc"),
            ("metal", "METLMisc"),
            ("wood|wooden", "WOODMisc"),
            ("stone|rock", "ROCKMisc"),
            ("plastic", "PLASMisc"),
            ("glass", "GLASMisc"),
        ]:
            if has(material):
                return cat
    if anyof("spells?|magic"):
        return "MAGSpel"
    if anyof("whoosh|whooshes|swooshes"):
        return "WHSH"
    if anyof("footsteps?"):
        return "FEETHmn"
    if anyof("motorcycles?|motorbike|sport bike"):
        return "VEHMoto"
    if anyof("car|corvette|aston martin|porsche|ferrari|bmw|audi|mustang") and has(
        "engine|gearshifts|revs|onbrd|accelerating|ext|exhaust"
    ):
        return "VEHCar"


SIMPLE = [
    ("lightning|thunder|thunderstorm", "THUN"),
    ("rain|rainfall|raining", "RAIN"),
    ("fireworks", "FRWKMisc"),
    ("fireball|spell|spells|firebuff|magic", "MAGSpel"),
    ("explosions?|explode|detonation|blast", "EXPLDsgn"),
    ("dragon", "CREADrgn"),
    ("zombie|monster|monstrous|undead", "CREAMnstr"),
    ("creature|beast", "CREABeast"),
    ("laugh|laughing|laughter|giggle", "VOXLaff"),
    ("scream|screaming|screams|yell", "VOXScrm"),
    ("whisper|whispering", "VOXWhsp"),
    ("breathing|breath|breathe|panting|inhale|exhale", "HMNBrth"),
    ("heartbeat", "HMNHart"),
    ("cough", "HMNCough"),
    ("coin|coins", "OBJCoin"),
    ("rifle", "GUNRif"),
    ("shotgun", "GUNShotg"),
    ("pistol|handgun", "GUNPis"),
    ("gunshot|gunfire", "GUNMisc"),
    ("siren", "ALRMSirn"),
    ("doorbell", "BELLDoor"),
    ("whoosh|woosh|whooshes", "WHSH"),
    ("swoosh|swish", "SWSH"),
    ("punch|slap|kick", "FGHTImpt"),
    ("splashes|splash|splashing", "WATRSplsh"),
    ("waterfall", "WATRFall"),
    ("drip|drips|dripping", "WATRDrip"),
    ("waves|wave", "WATRWave"),
    ("river|stream|creek", "WATRFlow"),
    ("helicopter", "AEROHeli"),
    ("crow|raven", "BIRDCrow"),
    ("birdsong|chirping|chirp", "BIRDSong"),
    ("birds?|birdcall", "BIRDMisc"),
    ("keyboard|typing", "CMPTKey"),
    ("switch", "MECHSwtch"),
    ("click", "MECHClik"),
    ("beep|beeps", "BEEP"),
    ("subway", "TRNSbwy"),
    ("train", "TRNMisc"),
    ("motorcycle", "VEHMoto"),
    ("truck", "VEHTruck"),
    ("fire|flame|fireplace", "FIREBurn"),
    ("wind|windy", "WIND"),
]


def by_name(p, catalog):
    file = p.split("\\")[-1].rsplit(".", 1)[0]
    head = re.split(r"[_ -]", file)[0]
    if head.lower() in ID and (
        head == CODES[ID[head.lower()]] or re.match(r"^[A-Za-z]+_", file) and len(head) >= 5
    ):
        return [CODES[ID[head.lower()]], "CatID"]
    name = " ".join(words(file))
    folder = " ".join(
        words(catalog.get(p) or " ".join(k.split(" - ", 1)[-1] for k in p.split("\\")[:-1]))
    )
    code = explicit(name, name + " " + folder)
    return [code, "이름·폴더"] if code and code.lower() in ID else ["", "미분류"]
