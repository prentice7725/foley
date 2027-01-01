Object.assign(dict,{
 '고양이':'cat|cats|kitten|kittens|meow|meows|moew|meowing|miaow|purring',
 '울음소리':'meow|meows|moew|meowing|miaow|bark|neigh|howl|chirp|croak|moo',
 '개 짖는 소리':'bark|barking|woof','개':'dog|dogs|puppy|woof','새':'birds?|chirping|sparrow|pigeon|crow|owl|seagull',
 '경보':'alarms?|warning|siren|alert|buzzer','엔진':'engines?|revving|ignition|gearshifts|idling',
 '비행기':'aircraft|aeroplane|airplane|jet|helicopter','천둥':'thunderstorm|thunder|lightning',
 '빗소리':'rain|rainfall|raining','파도':'surf|waves|ocean','바람':'wind|windy|hurricane',
 '발소리':'footsteps?|footfalls?|steps?|walk|walking|running|run|feet|foot|ftstep',
 '총성':'gunshots?|gunfire|shooting','총':'gun|rifle|pistol|shotgun|gunshots?|gunfire',
 '폭발':'explosions?|blast|explode|boom|bomb|grenade','유리':'glass|glas|bottle|crystal',
 '파괴':'breaking|break|breaks|broken|smash|shatter|shattering|debris|destroy|destruction',
 '타격':'hits?|impacts?|punch|slam|thud|smash|strike|clank|clang|clash|thump',
 '기합':'grunt|effort|efforts','비명':'screams?|screaming|shriek','웃음':'laugh|laughter|laughing|giggle',
 '문':'doors?|gate|doorbell','열기':'open|opens|opening','닫기':'close|closing|shut',
 '마법':'magic|magical|spells?|wizard|cast|mana|fireball|firebuff','괴물':'monsters?|creatures?|beast|zombie|dragon|growl|roar|demon|undead',
 '방어':'block|blocked|parry|defend|shield','활':'arrow|bow|bowstring','검':'swords?|blade|katana',
 '전자음':'beeps?|bleep|blip|synth|synthesizer|digital','알림':'notification|notify|ringtone|chime',
 '동전':'coins?|money','버튼':'button|buttons','픽셀':'pixel|8bit|chiptune','전환':'transitions?|whoosh|swish|swoosh|riser|sweep|woosh',
 '호흡':'breathing|breath|inhale|exhale|panting','얼음':'ice|frozen|freeze','눈길':'snow','흙':'dirt|mud|soil','풀':'grass|foliage','모래':'sand','자갈':'gravel|pebbles','종소리':'bell|bells|chime'
})
function tokens(s){
 return s.replace(/([a-z])([A-Z])/g,'$1 $2').replace(/([A-Z]+)([A-Z][a-z])/g,'$1 $2').replace(/[_\d-]/g,' ').toLowerCase()
}
function detect(s){let t=tokens(s).replace(/\b(arctic|wild|dramatic)\s+cat\b/g,' ');return rules.filter(([k,r])=>r.test(t)).map(([k])=>k)}
const unique=a=>[...new Set(a)]
function enrich(items){
 const folders=new Map(),families=new Map()
 function bucket(map,key,x){
  if(!map.has(key))map.set(key,{n:0,counts:new Map()})
  let b=map.get(key);b.n++
  for(let k of x.direct)b.counts.set(k,(b.counts.get(k)||0)+1)
  return b
 }
 for(let x of items){
  let stem=x.file.replace(/\.[^.]+$/,''),dir=x.p.slice(0,-x.file.length)
  x.direct=detect(stem)
  x.collection=catalog[x.p]||''
  let directory=dir.split('\\').map(part=>part.replace(/^.*? - /,'')).join(' ')
  x.where=detect(x.collection||directory)
  if(/^(VEH|TRN|AERO|BOAT)/.test(stem)||/arctic[ _-]+cat|textron wildcat/i.test(stem))x.direct.unshift('차량')
  x.folder=bucket(folders,dir,x)
  x.family=bucket(families,dir+tokens(stem).trim(),x)
  x.family.votes??=new Map()
  for(let tag of x.ai)if(tag!=='판단 보류'&&tag!=='미분석')x.family.votes.set(tag,1+(x.family.votes.get(tag)||0))
 }
 for(let x of items){
  const common=b=>[...b.counts].filter(([k,n])=>n>=3&&n/b.n>=.75).map(([k])=>k)
  let siblings=common(x.folder)
  let vote=[...x.family.votes].filter(([k,n])=>n>=2&&n/x.family.n>=.66).map(([k])=>k)
  let fromName=unique([...x.direct,...x.where,...siblings])
  let hints=fromName.filter(k=>!['반복','픽셀','열기','닫기','확인','취소'].includes(k))
  let named=hints.length>0
  let matches=x.ai.filter(k=>fromName.includes(k))
  let clues=unique([...fromName,...x.suggested.filter(k=>!named||matches.includes(k)||x.refKind||['저음','잔향','마찰','금속','물','유리','클릭','전자음','타격'].includes(k))])
  if(!named&&vote.length&&!x.refKind)clues=unique([...vote,...fromName])
  if(fromName.includes('고양이'))clues=['고양이',...(fromName.includes('울음소리')?['울음소리']:[]),'동물']
  if(fromName.includes('울음소리')&&!clues.includes('동물'))clues.push('동물')
  x.hybrid=unique(clues.map(k=>k==='미분석'?'미분류':k))
  x.reason=[vote.length?'같은 계열의 AI 다수 의견 · '+vote.join(', '):'',x.direct.length?'파일명 · '+x.direct.join(', '):'',x.family.n>1?'같은 이름의 변형 · '+x.family.n+'개':'',x.where.length?'폴더 및 목록 · '+x.where.join(', '):'',siblings.length?'폴더 내 공통 태그 · '+siblings.join(', '):'',x.collection?'팩 목록 · '+x.collection:'',x.refKind?x.refKind+' · '+x.suggested.join(', '):'','음향 AI · '+x.ai.join(', ')+' '+x.desc].filter(Boolean).join('\n')
  x.search=(x.p+' '+tokens(x.p)+' '+x.collection+' '+x.hybrid.join(' ')+' '+(x.hybrid.includes('고양이')?(x.hybrid.includes('울음소리')?'야옹 냥이 고양이울음 고양이소리':'냥이'):'')).toLowerCase()
  x.origin=matches.length?'이름 + AI':named?'이름·목록':x.refKind||'AI'
 }
}
