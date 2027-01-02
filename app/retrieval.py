"""Offline bilingual text-to-audio retrieval. Query words never leave localhost."""

import re, threading
from functools import lru_cache
import numpy as np
from categories import words
from semantic import Text, norm
from ucs import vecs

# Longest phrases win where Korean nouns overlap.
terms = """야옹|미야옹:cat meowing:meow kitten meowing:ANMLCat
고양이|냥이:cat:cat cats kitten:ANMLCat
골골|가르랑:purring:purr purring:ANMLCat
강아지|개가 짖|개 짖|멍멍|개짖:dog barking:dog bark barking puppy:ANMLDog
새소리|새가|새들|지저귀:birds chirping:bird birds chirping songbird:BIRDSong AMBBird
까마귀:crow cawing:crow raven:BIRDCrow
말발굽:horse hooves:horse hoof hooves:FEETHors
포효|으르렁|울부짖:roaring growl:roar roaring growl growling:
괴물|몬스터|괴수:monster creature:monster beast creature:CREAMnstr CREABeast
드래곤|용이:dragon:dragon:CREADrgn
좀비:zombie:zombie undead:CREAMnstr
비명|소리지르|절규:screaming:scream screaming yell:VOXScrm
웃음|웃는|웃고:laughing:laugh laughter giggle:VOXLaff
숨소리|호흡|숨을|헐떡:breathing:breath breathing panting:HMNBrth
기합|피격|신음:grunting in pain:grunt pain hit hurt:VOXEfrt
여자|여성:female voice:female woman girl:VOXFem
남자|남성:male voice:male man boy:VOXMale
속삭:whispering:whisper whispering:VOXWhsp
사람|인간:human:human person:
달리|달려|뛰어|뛰는:running:running run sprint:
발자국|발걸음|발소리|걷는|걸어:footsteps walking:steps footsteps footstep walk walking:FEETHmn
나뭇잎|낙엽:rustling leaves:leaf leaves:VEGELeaf
나무|목재:wooden:wood wooden:
철문:metal door:metal steel iron door:DOORMetl
금속|쇠붙이|철판|쇳|철제|강철|쇠가:metallic:metal metallic steel iron clang:
검이|검을|검으로|칼|검끼리|검과|대검|장검|검의|검 두:sword:sword swords blade:WEAPSwrd
갑옷:metal armor:armor armour:WEAPArmr
패링|막아내:parrying a sword:parry block:WEAPSwrd
휘두|휘익|휙|스윙:whoosh swinging:whoosh swing swoosh swish:WHSH SWSH
화살:arrow flying:arrow:WEAPArro
활시위:bow string:bow string:WEAPBow
총성|총을|총소리|총격|총알:gunshot:gunfire gunshot gun rifle pistol:GUNMisc
산탄총:shotgun:shotgun:GUNShotg
장전:reloading firearm:reload reloading magazine:GUNMech
폭발|폭탄|터지|터지는:explosion:explosion blast bomb explode:EXPLDsgn EXPLReal
마법|주문|스킬:magic spell:magic spell spells casting:MAGSpel
번개|전기:electric lightning:electric electricity lightning zap:ELECZap
화염|불꽃|불길:fire flame:fire flame flaming:FIREBurn
타격|충격|내리치|때리|부딪|부딫|충돌|맞는|치기:impact hitting:hit impact thud strike clash slam punch:
유리:glass:glass bottle:GLASBrk GLASImpt
깨지|깨뜨|부서|산산|박살|부수:shattering breaking:shatter crash break breaking smash broken:
돌바닥|돌길|바위|돌멩이|돌로:rock stone:rock stone concrete:
얼음:ice:ice frozen:
자갈:gravel:gravel pebbles:
눈길|눈밭|눈 위:snow:snow:
풀밭|잔디:grass:grass:
모래:sand:sand:
흙|진흙:dirt mud:dirt mud:
문이|문을|방문|문 여|문 닫:door:door gate:
열리|여는|열어:opening:open opening:
닫히|닫는|닫아:closing:close closing slam:
삐걱:creaking:creak squeak:DOORCreak
노크|똑똑:knock:knock knocking:DOORKnck
파도|바닷|바다:ocean waves:wave ocean waves beach surf:WATRWave WATRSurf
시냇|계곡|흐르|흐르는:water flowing:flow stream river creek:WATRFlow
물방울:water dripping:drop drip:WATRDrip
물속|수중:underwater:underwater:WATRUndwtr
물에|물웅덩이|첨벙|물 튀|물소리|물 위:water splashing:water splash puddle splashing:WATRSplsh
천둥|우레:thunder:thunder thunderstorm:THUN
비가|빗|장대비|소나기|비 오는|비 내리:rain falling:rain rainstorm rainfall:RAIN
폭풍:storm:storm hurricane:STORM
바람:wind blowing:wind windy gust:WIND WINDGust
동굴:cave:cave cavern:
숲|산림:forest:forest woods jungle:AMBForst
도시|거리:city street:city street urban:AMBUrbn
엔진:engine:engine motor:
오토바이|바이크:motorcycle:motorcycle bike:VEHMoto
자동차|차량|자동차가:car:car vehicle automobile:VEHCar
기차:train:train railway:TRNMisc
헬기|헬리콥터:helicopter:helicopter heli:AEROHeli
로봇:robot:robot robotic:
우주선:spaceship:spaceship spacecraft:SCIShip
레이저:laser:laser:LASRGun LASRBeam
경고|경보|사이렌:warning alarm:alarm alert warning siren:ALRMSirn UIAlert
버튼|클릭|버튼을:button click:button click clicking:UIClick
메뉴|인터페이스|유아이:game menu interface:menu ui interface:UIMisc UIClick
삐빅|삐 소리|비프:electronic beep:beep bleep:UIBeep BEEP
알림|띠링|딩동:notification chime:notification chime ding alert:UIAlert
보상|획득|성공:reward success:reward pickup success collect:
동전|코인:coins:coin coins:OBJCoin
취소:cancel:cancel:
확인|선택:select confirm:select confirm:
묵직|무거|무겁|육중|둔탁:heavy deep:heavy deep thud low:
날카|쨍:sharp:sharp bright:
높은|고음:high pitched:high:
저음|낮은:bassy low pitched:bass low:
부드|조용|은은:soft quiet:soft gentle quiet:
가벼|가볍:light:light small:
빠른|빠르게:fast:fast quick:
느린|천천히:slow:slow:
멀리|먼 곳:distant:distant far:
잔향|메아리|울려:echoing reverberant:echo reverb:
짧:short:short:
긴 |길게|길고:long:long:
반복|루프:loop:loop looping:"""
RULES = [
    (a.split("|"), b, c.split(), d.split())
    for a, b, c, d in (line.split(":") for line in terms.splitlines())
]


class Search:
    def __init__(self, rows, assignments):
        self.text = None
        self.lock = threading.Lock()
        self.audio = vecs(rows)
        self.valid = np.linalg.norm(self.audio, axis=1) > 0.5
        self.codes = [assignments.get(p, [""])[0] for p, *_ in rows]
        self.tokens = [set(words(p.split("\\")[-1].rsplit(".", 1)[0])) for p, *_ in rows]
        self.folder = [
            set(words(" ".join(x.split(" - ", 1)[-1] for x in p.split("\\")[:-1])))
            for p, *_ in rows
        ]
        self.dur = np.array([d for _, s, d, *_ in rows])
        self.post = {}
        for i, (code, t, f) in enumerate(zip(self.codes, self.tokens, self.folder)):
            for w in t | f | {code}:
                self.post.setdefault(w, []).append((i, 1 if w in t or w == code else 0.45))

    def query(self, q):
        with self.lock:
            return self.run(q)

    def embed(self, prompt):
        """번역이나 보완 없이 영어 묘사를 바로 벡터로 바꾼다."""
        with self.lock:
            if self.text is None:
                self.text = Text()
            return self.text.embed(prompt)

    @lru_cache(maxsize=16)
    def run(self, q):
        if self.text is None:
            self.text = Text()
        text = self.text
        ko = bool(re.search("[가-힣]", q))
        english = text.translate(q).strip()
        if ko:
            if "야옹" in q:
                english = (
                    "a cat meowing"
                    if len(q) < 22
                    else re.sub(r"whispers?|cries|yaong", "meowing", english, flags=re.I)
                )
            if "묵직" in q:
                english = re.sub(r"stale|squirrel|thick|dull", "heavy", english, flags=re.I)
        if "<unk>" in english or not re.search("[a-zA-Z]", english):
            english = ""
        raw = set(words(q))
        hints = []
        priority = np.zeros(len(self.codes), "f")
        boost = np.zeros(len(self.codes), "f")
        for phrases, h, labels, codes in RULES:
            if h == "cat" and "cat meowing" in hints:
                continue
            if any(p in q for p in phrases) or raw.intersection(labels):
                hints.append(h)
                hits = {}
                for key in labels + codes:
                    for idx, w in self.post.get(key, ()):
                        hits[idx] = max(w, hits.get(idx, 0))
                for idx, w in hits.items():
                    boost[idx] += w
                    if h in (
                        "sword",
                        "cat meowing",
                        "dog barking",
                        "monster creature",
                        "door",
                        "magic spell",
                        "gunshot",
                        "button click",
                        "birds chirping",
                        "engine",
                        "glass",
                        "coins",
                        "footsteps walking",
                        "thunder",
                        "laser",
                        "dragon",
                    ):
                        priority[idx] += 0.19 * w
                    if h == "cat meowing" and any(
                        k in self.tokens[idx] for k in ["meow", "meowing", "moew"]
                    ):
                        priority[idx] += 0.14
                    if (
                        h == "footsteps walking"
                        and re.search("걷|걸어|walk", q)
                        and self.tokens[idx].intersection({"walk", "walking"})
                    ):
                        priority[idx] += 0.12
                    if (
                        h == "footsteps walking"
                        and "running" in hints
                        and self.tokens[idx].intersection({"walk", "walking"})
                    ):
                        priority[idx] -= 0.14
        if raw:
            for w in raw - {
                "a",
                "the",
                "an",
                "on",
                "of",
                "and",
                "to",
                "in",
                "is",
                "with",
                "sound",
                "audio",
                "for",
                "at",
                "from",
                "this",
                "that",
                "into",
            }:
                for i, weight in self.post.get(w, ()):
                    boost[i] += 0.32 * weight
        if ko and any(k in q for k in ["거대", "커다란", "커다랗", "엄청 큰"]):
            hints.insert(0, "massive")
        if ko and any(k in q for k in ["작은", "조그만", "귀여운"]):
            hints.insert(0, "small")
        prompt = " ".join(dict.fromkeys(hints))
        if raw:
            prompt += " " + " ".join(sorted(raw))
        prompt = prompt.strip()
        if not english and not prompt:
            raise ValueError("다른 표현이나 영어로 입력해 주세요.")
        v = text.embed(english or prompt)
        if prompt and ko:
            mix = 0.72 if len(hints) > 1 or "meowing" in prompt else 0.48
            v = norm((1 - mix) * v + mix * text.embed(prompt))
        sim = self.audio @ v
        score = sim + np.minimum(priority, 0.38) + 0.155 * np.minimum(2.5, boost)
        if "short" in hints:
            score -= np.where(self.dur > 2, 0.14, 0)
        if "long" in hints:
            score -= np.where((self.dur < 2) & (self.dur > 0), 0.12, 0)
        order = np.argsort(-score)
        return {
            "translation": english,
            "hint": prompt if ko else "",
            "ids": [int(i) for i in order if self.valid[i]],
            "pure": [int(i) for i in np.argsort(-sim) if self.valid[i]],
        }
