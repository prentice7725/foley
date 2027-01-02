"""장면을 여러 소리 요소로 나누고, 요소마다 내 라이브러리에서 후보를 찾는다.

계속 흐르는 바탕음(bed), 가끔 들리는 소리(spot), 행동에 맞추는 소리(action)로 나누는
방식은 게임 환경음 제작과 자동 음경(soundscape) 생성 연구에서 널리 쓰는 구조다.
"""

from itertools import zip_longest
import re
import threading

from categories import ROWS, words

CATEGORY = {r["CatID"]: r["Category"] for r in ROWS}
# 역할별 최대 개수. 요소가 너무 많으면 고르기도, 겹쳐 듣기도 어렵다.
LIMITS = {"bed": 4, "spot": 8, "action": 4}
PICKS = 12
FILLER = set("a an the of in on at to and with from by for into sound sounds".split())
# 분류가 달라도 이름이 맞으면 바탕음으로 쓸 수 있는 분류.
NATURAL = {"AMBIENCE", "WATER", "WIND", "VEGETATION", "BIRDS"}

# 이름 | 역할 | 표시 | 영어 묘사(CLAP) | 파일명 단어 | 함께 있어야 하는 단어 | UCS 코드
ELEMENT_TABLE = """
forest|bed|숲 공기|quiet forest ambience|forest woods woodland||AMBForst
leaves|bed|나뭇잎 바람|wind blowing through tree leaves|leaves foliage|wind rustle rustling breeze|WINDVege
birdsong|bed|새들이 우는 숲|birdsong ambience|birdsong dawn|bird birds chorus ambience|AMBBird
lake|bed|호숫가|calm lake shore ambience|lake lakeside pond||AMBLake
lapping|bed|찰랑이는 물결|gentle water lapping on the shore|lapping lap ripple||WATRLap
stream|bed|흐르는 물|small stream flowing|stream river creek brook||WATRFlow
waterfall|bed|폭포|waterfall|waterfall||WATRFall
surf|bed|파도|ocean waves on a beach|surf waves ocean sea beach shore||AMBSea WATRSurf WATRWave
harbor|bed|항구|harbor ambience with boats|harbor harbour dock marina port||AMBNaut
ship|bed|배 안|creaking wooden ship interior|ship boat hull|creak creaking interior ambience wood|AMBNaut
underwater|bed|물속|underwater ambience|underwater submerged||AMBUndwtr WATRUndwtr
cave|bed|동굴 울림|cave ambience|cave cavern tunnel underground||AMBUndr
dungeon|bed|던전 울림|dark dungeon ambience|dungeon crypt catacomb||AMBUndr
swamp|bed|늪지|swamp ambience with frogs and insects|swamp marsh bog wetland||AMBSwmp
jungle|bed|정글|tropical jungle ambience|jungle rainforest tropical||AMBTrop
desert|bed|사막 바람|desert wind|desert dune||AMBDsrt
snowwind|bed|눈보라|cold blizzard wind|blizzard snowstorm arctic tundra||AMBTndra
mountain|bed|산바람|wind on a mountain top|mountain alpine cliff||AMBAlpn
meadow|bed|들판|open field ambience|meadow field grassland prairie countryside||AMBGras AMBRurl
farm|bed|농장|farm ambience with animals|farm farmyard barn||AMBFarm
village|bed|마을|small village ambience|village town hamlet||AMBTown AMBHist
market|bed|시장|busy market crowd|market bazaar||AMBMrkt
tavern|bed|선술집|medieval tavern crowd|tavern inn pub bar||AMBRest
castle|bed|성 안|large stone hall ambience|castle hall throne|ambience amb room interior tone|AMBHist
church|bed|성당 울림|church interior ambience|church cathedral temple monastery||AMBRlgn
city|bed|도시|city street ambience|city urban downtown street||AMBUrbn
traffic|bed|차 지나는 길|road traffic|traffic highway road||AMBTraf
park|bed|공원|park ambience|park playground||AMBPark
cafe|bed|카페|cafe ambience with people talking|cafe coffee restaurant diner||AMBRest
room|bed|실내 공기|quiet room tone|roomtone room house apartment|tone ambience amb interior quiet|AMBRoom AMBHome
office|bed|사무실|office ambience|office||AMBOffc
school|bed|학교|school hallway ambience|school classroom||AMBSchl
hospital|bed|병원|hospital ambience|hospital clinic||AMBHosp
factory|bed|공장|factory machinery ambience|factory industrial warehouse||AMBInd
hitech|bed|기계실 울림|science fiction laboratory hum|lab laboratory server reactor||AMBTech AMBSci
spaceship|bed|우주선 안|spaceship interior hum|spaceship spacecraft starship space|ambience amb hum interior engine drone|AMBSci
station|bed|역|train station ambience|station subway metro terminal||AMBTran
battle|bed|전장|distant battlefield ambience|battlefield battle war warfare||AMBWar CRWDBatl
crowd|bed|사람들 웅성거림|crowd murmuring|crowd walla people chatter||CRWDWalla CRWDConv CRWDMisc
fire|bed|모닥불|campfire crackling|campfire fireplace bonfire crackle crackling fire||FIRECrkl FIREBurn
lava|bed|용암|bubbling lava|lava magma volcano||NATDVolc
rain|bed|빗소리|steady rain|rain rainfall raining||RAIN RAINVege RAINConc RAINWood
storm|bed|폭풍|heavy thunderstorm|storm thunderstorm||STORM
wind|bed|바람|soft wind blowing|wind windy breeze||WIND WINDGust WINDTurb
eerie|bed|불길한 울림|dark eerie horror drone|eerie horror drone dark creepy|ambience amb drone atmosphere horror|AMBDsgn
mystic|bed|신비로운 울림|mystical magical ambience|mystical mystic ethereal fantasy magical enchanted|ambience amb drone atmosphere pad|AMBFant
nightbugs|bed|밤 풀벌레|crickets at night|cricket crickets cicada night|cricket crickets cicada insect insects ambience amb|AMBInsc
insects|spot|풀벌레|insect buzzing and chirping|insect insects cricket cicada bug fly bee||ANMLInsc AMBInsc
songbird|spot|새소리|single songbird chirping|bird birds songbird sparrow robin chirp chirping tweet||BIRDSong BIRDMisc
owl|spot|부엉이|owl hooting at night|owl hoot||
crow|spot|까마귀|crow cawing|crow raven caw||BIRDCrow
gull|spot|갈매기|seagulls calling|seagull gull gulls||BIRDSea
waterbird|spot|물새|duck or loon calling on a lake|duck loon goose heron swan||BIRDWade BIRDFowl
parrot|spot|열대 새|tropical bird call|parrot macaw toucan||BIRDTrop
hawk|spot|맹금류|hawk screech|hawk eagle falcon||BIRDPrey
frog|spot|개구리|frogs croaking|frog toad croak ribbit||ANMLAmph
wolf|spot|늑대|wolf howling|wolf howl howling coyote||ANMLWdog
bat|spot|박쥐|bats squeaking and flapping|bats||ANMLBat
rat|spot|쥐|rats squeaking|rat rats mouse mice rodent|squeak squeaks squeaking scurry rat rats rodent animal|ANMLRdnt
dog|spot|개 짖는 소리|dog barking in the distance|dog bark barking||ANMLDog
cat|spot|고양이|cat meowing|cat meow||ANMLCat
livestock|spot|가축|cow sheep and chicken|cow sheep goat chicken rooster pig||ANMLFarm
horse|spot|말|horse neighing|horse neigh whinny||ANMLHors
monkey|spot|원숭이|monkey calling|monkey gorilla ape chimp||ANMLPrim
snake|spot|뱀|snake hissing|snake rattlesnake||ANMLRept
monster|spot|괴물 소리|distant monster growl|monster zombie ghoul growl||CREAMnstr CREABeast
ghost|spot|유령|ghostly whisper|ghost spirit whisper whispers wraith||CREAEthr VOXWhsp
twig|spot|나뭇가지|twig snapping|twig branch branches|snap snapping crack break rustle twig tree|VEGETree
rustle|spot|풀숲 바스락|rustling bushes|rustle rustling bush bushes||VEGELeaf VEGEGras
splash|spot|물 튀는 소리|small water splash|splash splashes||WATRSplsh
drip|spot|물방울|water dripping in a cave|drip drips dripping droplet||WATRDrip
bubble|spot|물거품|underwater bubbles|bubble bubbles bubbling||WATRBubl
thunder|spot|천둥|distant thunder rumble|thunder lightning||THUN
gust|spot|돌풍|strong wind gust|gust gusts||WINDGust
rocks|spot|돌 구르는 소리|small rocks falling|rock rocks stone stones rubble debris pebble pebbles|fall falling roll rolling slide debris rubble|ROCKCrsh ROCKMvmt
woodcreak|spot|나무 삐걱|old wood creaking|wood wooden floorboard plank|creak creaks creaking|WOODFric
doorcreak|spot|문 삐걱|old door creaking open|door gate|creak creaks creaking squeak|DOORCreak
chain|spot|사슬|metal chains rattling|chain chains||CHAINMvmt CHAINHndl CHAINMisc
torch|spot|횃불|torch flame burning|torch||FIRETrch
bell|spot|종소리|church bell tolling|bell bells|church tower toll tolling large big temple|BELLLrg
gong|spot|징|temple gong|gong||BELLGong
hammer|spot|망치질|blacksmith hammering on an anvil|anvil blacksmith forge hammer hammering||
mugs|spot|잔 부딪히는 소리|clinking glasses and mugs|mug cup glass glasses dish dishes tableware|clink clinking cheers toast clatter|
laugh|spot|웃음소리|people laughing|laugh laughing laughter||CRWDLaff VOXLaff
coins|spot|동전|coins jingling|coin coins||OBJCoin
horn|spot|경적|car horn honking|horn honk|car truck vehicle traffic honk|
siren|spot|사이렌|distant police siren|siren||ALRMSirn
carpass|spot|차 지나가는 소리|car passing by|car truck bus motorcycle vehicle|pass passby passing by drive driving|
train|spot|열차|train passing|train subway tram||TRNMisc TRNSbwy
foghorn|spot|뱃고동|ship foghorn|foghorn||
beeps|spot|기계 신호음|electronic computer beeps|beep beeps bleep computer||BEEP
spark|spot|전기 스파크|electric sparks|spark sparks electricity arcing||
steam|spot|증기|steam hiss release|steam hiss||WATRStm
metalhit|spot|쇠 부딪히는 소리|distant metal clang|metal|clang clank bang|METLImpt
keyboard|spot|키보드|typing on a keyboard|keyboard typing||CMPTKey
phone|spot|전화벨|telephone ringing|phone telephone|ring ringing ringtone bell|
clock|spot|시계|clock ticking|clock tick ticking||
fridge|spot|냉장고|refrigerator hum|fridge refrigerator||
pages|spot|책장 넘기는 소리|turning book pages|page pages book||
schoolbell|spot|학교 종|school bell ringing|school bell|bell|
heartmonitor|spot|심박 측정기|hospital heart monitor beeping|monitor ecg ekg|heart hospital medical beep ecg ekg|
shots|spot|총성|distant gunshots|gunshot gunfire gunshots||GUNMisc
blast|spot|폭발|distant explosion|explosion explosions blast||EXPLDsgn
swords|spot|칼 부딪히는 소리|swords clashing|sword swords parry||WEAPSwrd
shout|spot|함성|soldiers shouting|shout shouts yell battlecry warcry||CRWDAngr
icecrack|spot|얼음 갈라짐|ice cracking|ice|crack cracking break|ICEBrk
chime|spot|반짝이는 마법|magical shimmering chimes|chime chimes shimmer sparkle twinkle||
rumble|spot|땅울림|deep earthquake rumble|rumble earthquake quake||NATDQuak
stepgrass|action|풀 밟기|footsteps on grass|footstep footsteps step steps walk walking|grass|
stepleaves|action|낙엽 밟기|footsteps on dry leaves|footstep footsteps step steps walk walking|leaves leaf forest twigs|
stepwater|action|물속 걷기|footsteps in shallow water|footstep footsteps step steps walk walking wade wading|water puddle shallow wade wading|
stepmud|action|진흙 밟기|footsteps in mud|footstep footsteps step steps walk walking|mud muddy swamp|
stepstone|action|돌바닥 걷기|footsteps on stone floor|footstep footsteps step steps walk walking|stone rock concrete tile cave|
stepsand|action|모래 밟기|footsteps on sand|footstep footsteps step steps walk walking|sand beach|
stepsnow|action|눈 밟기|footsteps in snow|footstep footsteps step steps walk walking|snow|
stepgravel|action|자갈 밟기|footsteps on gravel|footstep footsteps step steps walk walking|gravel dirt pebbles|
stepwood|action|나무 바닥 걷기|footsteps on a wooden floor|footstep footsteps step steps walk walking|wood wooden|
stepmetal|action|철판 걷기|footsteps on metal floor|footstep footsteps step steps walk walking|metal grate|
swim|action|헤엄|swimming in water|swim swimming paddle paddling rowing oar||WATRMvmt
door|action|문 여닫기|door opening and closing|door|open opening close closing|DOORWood DOORMetl
armor|action|갑옷 움직임|armor movement|armor armour||WEAPArmr
swing|action|무기 휘두르기|weapon swing whoosh|whoosh swing swoosh swish||WHSH SWSH
"""
ELEMENTS = {}
for line in ELEMENT_TABLE.strip().splitlines():
    key, role, ko, en, names, need, codes = line.split("|")
    ELEMENTS[key] = dict(
        role=role, ko=ko, en=en, names=names.split(), need=need.split(), codes=codes.split()
    )

# 표시 | 장면을 뜻하는 단어 | 요소. 앞에 +가 붙으면 낮에만, -가 붙으면 밤에만 쓴다.
SCENE_TABLE = """
숲|숲 숲속 수풀 산림 삼림 forest woods woodland|forest +birdsong -nightbugs leaves +songbird -owl twig rustle insects -wolf stepleaves stepgrass
호수|호수 호숫가 연못 저수지 못가 lake pond|lake lapping frog waterbird splash stepwater stepgrass swim
강|강 강가 강변 계곡 시냇물 시냇가 개울 하천 냇가 river stream creek valley|stream +songbird splash frog insects stepwater stepgravel
폭포|폭포 waterfall|waterfall splash +songbird rocks stepstone
바다|바다 바닷가 해변 해안 해변가 백사장 파도 sea ocean beach coast|surf wind gull splash stepsand stepwater swim
항구|항구 부두 선착장 포구 harbor port dock|harbor lapping gull foghorn woodcreak bell stepwood
배|배 선박 해적선 범선 갑판 뱃머리 ship boat|ship surf gull woodcreak foghorn stepwood
물속|물속 수중 심해 바닷속 해저 underwater|underwater bubble rumble swim
동굴|동굴 굴 지하 광산 갱도 cave cavern mine underground|cave drip bat rocks rumble stepstone
던전|던전 지하감옥 감옥 미궁 dungeon prison|dungeon drip chain torch rat doorcreak monster stepstone door armor
늪|늪 늪지 늪지대 습지 swamp marsh|swamp frog insects bubble snake splash stepmud stepwater
정글|정글 밀림 열대우림 jungle rainforest|jungle parrot monkey insects frog snake twig stepleaves
사막|사막 모래언덕 desert|desert wind gust insects snake hawk stepsand
설원|설원 눈 눈밭 눈보라 설산 빙하 얼음 겨울 snow ice winter arctic|snowwind wind gust icecrack -wolf stepsnow
산|산 산속 산길 산골 산꼭대기 절벽 봉우리 mountain cliff|mountain wind leaves hawk rocks gust stepgravel stepgrass
초원|초원 들판 평원 풀밭 들 언덕 meadow field plains grassland|meadow wind +songbird insects -nightbugs rustle stepgrass
농장|농장 목장 시골 농촌 논밭 farm ranch countryside|farm meadow livestock horse dog insects -nightbugs stepgravel door
마을|마을 동네 읍내 village town|village crowd dog livestock hammer bell laugh stepgravel door
시장|시장 장터 상점가 상점 market bazaar shop|market crowd coins laugh horse stepstone
선술집|선술집 술집 주점 여관 펍 tavern inn pub|tavern fire mugs laugh coins woodcreak stepwood door
성|성 성안 성채 왕궁 궁전 궁궐 요새 castle palace fortress|castle fire torch bell doorcreak chain stepstone armor door
성당|성당 교회 사원 신전 절 수도원 church cathedral temple|church bell gong torch stepstone door
도시|도시 도심 거리 길거리 시내 번화가 city street downtown urban|city traffic crowd horn siren carpass dog stepstone
골목|골목 골목길 뒷골목 alley|city drip cat dog siren metalhit stepstone
공원|공원 놀이터 park playground|park +birdsong +songbird dog laugh insects rustle stepgravel stepgrass
카페|카페 식당 레스토랑 커피숍 cafe restaurant|cafe crowd mugs laugh stepwood door
집|집 방 거실 침실 오두막 집안 실내 house home room cabin|room clock fridge woodcreak phone stepwood door
사무실|사무실 회사 office|office keyboard phone beeps stepwood door
학교|학교 교실 복도 school classroom|school schoolbell laugh clock pages stepstone door
도서관|도서관 서재 library study|room pages clock woodcreak stepwood door
병원|병원 병실 응급실 hospital|hospital heartmonitor siren phone stepstone door
공장|공장 창고 발전소 factory warehouse industrial|factory steam metalhit spark beeps stepmetal stepstone door
연구소|연구소 연구실 실험실 기지 서버실 lab laboratory|hitech beeps spark steam keyboard stepmetal door
우주선|우주선 우주 우주정거장 spaceship space starship|spaceship hitech beeps spark steam metalhit stepmetal door
역|역 기차역 지하철 지하철역 전철역 승강장 station subway metro|station crowd train beeps stepstone
전장|전장 전쟁터 전쟁 전투 싸움 보스전 battle war battlefield|battle shout swords blast shots horse armor swing stepgravel
폐허|폐허 폐가 흉가 유적 폐건물 ruins abandoned|wind eerie doorcreak woodcreak rocks rat crow stepstone stepwood
묘지|묘지 무덤 공동묘지 graveyard cemetery tomb|wind eerie crow -owl bell ghost rustle stepgravel
화산|화산 용암 분화구 volcano lava|lava fire rumble rocks steam bubble stepstone
야영지|야영지 모닥불 캠프 캠핑 캠핑장 야영 camp campfire|fire -nightbugs insects -owl twig -wolf laugh stepgrass stepleaves
대장간|대장간 대장장이 forge blacksmith smithy|fire hammer metalhit steam torch coins stepstone
"""
SCENES = []
for line in SCENE_TABLE.strip().splitlines():
    ko, keys, parts = line.split("|")
    SCENES.append((ko, keys.split(), parts.split()))

# 시간, 날씨, 분위기처럼 장면에 덧붙는 단어.
MOOD_TABLE = """
밤|밤 한밤 한밤중 밤중 밤하늘 심야 새벽 야간 달빛 night midnight|
낮|낮 대낮 한낮 아침 오후 햇살 봄 day morning|
비|비 빗속 장마 소나기 빗방울 비오는 rain rainy|rain drip thunder
폭풍|폭풍 폭풍우 천둥 번개 태풍 storm thunder stormy|storm thunder wind gust
바람|바람 바람결 windy wind|wind leaves gust
으스스한|으스스한 무서운 공포 어두운 음산한 불길한 섬뜩한 소름 dark scary horror creepy eerie|eerie ghost crow monster
신비로운|신비로운 신비한 마법 마법의 요정 환상 몽환적인 magic magical mystical fairy|mystic chime
"""
MOODS = []
for line in MOOD_TABLE.strip().splitlines():
    ko, keys, parts = line.split("|")
    MOODS.append((ko, keys.split(), parts.split()))

# 단어 뒤에 붙는 말. 한 글자 단어가 ‘비밀’이나 ‘강한’에 잘못 걸리지 않게 이 말만 허용한다.
ENDINGS = (
    "에서의 에서는 에서 에는 으로 처럼 오는 내리는 부는 치는 속의 안의 위의 아래 근처 옆의 "
    "속 안 위 옆 앞 가 이 은 는 을 를 의 에 로 과 와 랑 도 인 쪽"
).split()
LOOKUP = {k: name for name, keys, _ in MOODS + SCENES for k in keys}
_by_length = sorted((k for k in LOOKUP if not k.isascii()), key=len, reverse=True)
_piece = "|".join(_by_length)
COMPOUND = re.compile(f"(?:(?:{_piece})(?:{'|'.join(ENDINGS)})*)+")
KEY = re.compile(_piece)
LONG = re.compile("|".join(k for k in _by_length if len(k) > 1))


def read_scene(text):
    """문장에서 장면과 분위기 단어를 나온 순서대로 찾는다."""
    found = []
    for token in re.findall("[가-힣]+|[a-z]+", text.lower()):
        if token.isascii():
            hits = [k for k in (token, token.removesuffix("s")) if k in LOOKUP][:1]
        elif COMPOUND.fullmatch(token):
            hits = KEY.findall(token)
        else:
            hits = LONG.findall(token)
        found += [LOOKUP[k] for k in hits]
    return list(dict.fromkeys(found))


def compose(names):
    """알아들은 단어를 소리 요소 목록으로 바꾼다. 여러 장면은 번갈아 섞는다."""
    night = "밤" in names and "낮" not in names
    groups = [parts for table in (MOODS, SCENES) for ko, _, parts in table if ko in names]
    chosen = []
    for row in zip_longest(*groups):
        for part in row:
            if not part or part[0] == ("+" if night else "-"):
                continue
            chosen.append(part.lstrip("+-"))
    order = list(LIMITS)
    return sorted(dict.fromkeys(chosen), key=lambda k: order.index(ELEMENTS[k]["role"]))


def stem(word):
    return word[:-1] if len(word) > 3 and word[-1] == "s" and word[-2] != "s" else word


class Scenes:
    def __init__(self, rows, codes, engine=None):
        self.rows, self.codes, self.engine = rows, codes, engine
        self.lock = threading.Lock()
        self.post = None
        self.vectors = {}

    def index(self):
        """처음 쓸 때 한 번만 단어별 목록을 만든다."""
        self.post, self.family = {}, []
        for i, (path, *_) in enumerate(self.rows):
            *parents, file = path.split("\\")
            name = {stem(w) for w in words(file.rsplit(".", 1)[0])}
            folder = {stem(w) for p in parents for w in words(p.split(" - ", 1)[-1])}
            for w in name | folder:
                self.post.setdefault(w, {})[i] = w in name
            plain = re.sub(r"[\W\d_]+", "", file.rsplit(".", 1)[0].lower())
            self.family.append((parents[0] if parents else "", plain or "/".join(parents)))

    def suggest(self, text, manual=None, extra=()):
        """extra는 사전에 없는 소리를 직접 더하는 (역할, 영어 묘사) 목록이다."""
        with self.lock:
            if self.post is None:
                self.index()
            codes = self.codes
            if manual:
                codes = [manual.get(r[0], c) for r, c in zip(self.rows, codes)]
            names = read_scene(text)
            keys = compose(names)
            if not keys and not extra:
                return {"scene": names, "layers": self.by_sentence(text)}
            members = {}
            for i, code in enumerate(codes):
                if code:
                    members.setdefault(code, []).append(i)
            layers = []
            left = dict(LIMITS)
            for key in keys:
                e = ELEMENTS[key]
                # 찾지 못한 요소는 자리를 차지하지 않고 다음 요소로 넘어간다.
                if not left[e["role"]]:
                    continue
                picks = self.find(e, codes, members)
                left[e["role"]] -= bool(picks)
                layers.append(dict(role=e["role"], ko=e["ko"], en=e["en"], picks=picks))
            for role, prompt in extra:
                e = dict(role=role, ko=prompt, en=prompt, codes=[], need=[])
                e["names"] = e["every"] = [w for w in words(prompt) if w not in FILLER]
                layers.append(
                    dict(role=role, ko=prompt, en=prompt, picks=self.find(e, codes, members))
                )
            return {"scene": names, "layers": layers}

    def find(self, element, codes, members):
        """후보를 [목록 순번, 이름이나 분류로 찾았는지] 쌍으로 돌려준다."""
        bed = element["role"] == "bed"
        wanted = set(element["codes"])
        related = {CATEGORY[c] for c in wanted}
        score = {}
        for word in {stem(w) for w in element["names"]}:
            for i, in_name in self.post.get(word, {}).items():
                if codes[i] and codes[i] not in wanted:
                    category = CATEGORY.get(codes[i])
                    other = category not in related
                    # ‘Forest Footstep’을 숲 바탕음으로, ‘Forest’ 폴더의 모든 파일을 숲으로 보지 않는다.
                    if other and wanted and (not in_name or bed and category not in NATURAL):
                        continue
                score[i] = score.get(i, 0) + (1 if in_name else 0.45)
        if element.get("every"):
            # 직접 쓴 묘사는 단어 하나만 겹치는 파일까지 이름이 맞는다고 보지 않는다.
            posts = [self.post.get(stem(w), {}) for w in element["every"]]
            score = {i: v for i, v in score.items() if all(i in p for p in posts)}
        score = {i: min(v, 1.6) for i, v in score.items()}
        for code in wanted:
            for i in members.get(code, ()):
                score[i] = score.get(i, 0) + 1.2
        if element["need"]:
            need = {}
            for word in {stem(w) for w in element["need"]}:
                for i, in_name in self.post.get(word, {}).items():
                    need[i] = max(need.get(i, 0), 0.6 if in_name else 0.4)
            score = {
                i: v + need.get(i, 0) for i, v in score.items() if i in need or codes[i] in wanted
            }
        for i in score:
            if wanted and codes[i] and CATEGORY.get(codes[i]) not in related:
                score[i] -= 0.5
        named = set(score)
        if self.engine:
            near = self.listen(element["en"])
            for i in score:
                score[i] += 0.35 * float(near[i])
            for i in near.argsort()[::-1][:60]:
                i = int(i)
                if near[i] < 3 or i in score:
                    continue
                if bed and codes[i] and codes[i][:3] != "AMB" and codes[i] not in wanted:
                    continue
                score[i] = 0.35 * float(near[i])
        loops = self.post.get("loop", {})
        for i in list(score):
            seconds = self.rows[i][2]
            if not seconds:
                continue
            if bed:
                if seconds < 2 or seconds < 5 and i not in loops:
                    del score[i]
                else:
                    score[i] += 0.5 if seconds >= 15 else 0.25 if i in loops else 0
            elif seconds > 20:
                score[i] -= 0.8
        order = sorted(score, key=lambda i: (-score[i], i))
        return [[i, i in named] for i in self.spread(order)[:PICKS]]

    def spread(self, order):
        """번호나 형식만 다른 파일은 뒤로 보내 서로 다른 소리를 먼저 보여 준다."""
        first, rest, seen = [], [], set()
        for i in order:
            (rest if self.family[i] in seen else first).append(i)
            seen.add(self.family[i])
        return first + rest

    def listen(self, prompt):
        """CLAP 유사도를 이 라이브러리 안의 표준 점수로 바꾼다."""
        if prompt not in self.vectors:
            self.vectors[prompt] = self.engine.embed(prompt)
        near = self.engine.audio @ self.vectors[prompt]
        valid = self.engine.valid
        if not valid.any():
            return near * 0
        near = (near - near[valid].mean()) / max(float(near[valid].std()), 1e-6)
        near[~valid] = 0
        return near

    def by_sentence(self, text):
        """사전에 없는 장면은 AI 문장 검색 결과를 길이로 나눠 보여 준다."""
        if not self.engine:
            return []
        ids = self.engine.query(text)["ids"][:240]
        layers = []
        for role, ko, count, fits in [
            ("bed", "바탕음", 2, lambda s: s >= 8),
            ("spot", "어울리는 소리", 4, lambda s: 0 < s < 8),
        ]:
            found = self.spread([i for i in ids if fits(self.rows[i][2])])
            for n in range(count):
                picks = [[i, False] for i in found[n::count][:PICKS]]
                if picks:
                    layers.append(dict(role=role, ko=f"{ko} {n + 1}", en="", picks=picks))
        return layers
