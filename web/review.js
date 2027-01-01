const review=(()=>{
 const box=$('reviewBox'), audio=$('revAudio'), tabs=[...box.querySelectorAll('[data-tab]')]
 const kept=JSON.parse(localStorage.getItem(storeKey('reviewKept'))||'{}')
 const cache=new Map(), learned=new Map(), hints=new Map()
 let tab='pending', selected=null, learning=false, busy=false, failed=false, changed=false
 let queues={}, visible=[], limit=80, comparing=false, custom=false
 const done=x=>!!manualUcs[x.p]||kept[x.p]===x.auto
 const reason=x=>manualUcs[x.p]?'내 분류':done(x)?'기존 유지':learned.has(x)?'학습 추천':!x.auto?'미분류':hints.has(x)?'음향 불일치':x.evidence
 const suggested=x=>learned.get(x)?.code||hints.get(x)
 function update(){
  const pending=[], complete=[], recommendations=[]
  for(const x of all){
   if(done(x))complete.push(x)
   else if(learned.has(x))recommendations.push(x)
   else if(!x.auto||hints.has(x))pending.push(x)
  }
  recommendations.sort((a,b)=>learned.get(b).score-learned.get(a).score)
  pending.sort((a,b)=>Number(hints.has(b))-Number(hints.has(a)))
  queues={pending:[...recommendations,...pending],learn:recommendations,done:complete,all}
  $('reviewCount').textContent=queues.pending.length.toLocaleString()
  for(const [i,t] of tabs.entries()){
   t.textContent=['검토 대기','학습 추천','검토 완료','전체'][i]+'  '+queues[t.dataset.tab].length.toLocaleString()
   t.setAttribute('aria-pressed',String(t.dataset.tab===tab))
  }
  $('revStatus').textContent=!learning?'기본 모드 · 소리 비교와 학습 추천은 AI 모드에서 사용할 수 있어요.':
   busy?'직접 고친 분류와 비슷한 소리를 찾고 있어요…':failed?'일부 추천을 불러오지 못했어요. 검토함을 다시 열면 재시도합니다.':
   '직접 지정한 분류 '+all.filter(x=>manualUcs[x.p]).length.toLocaleString()+'개 · 추천은 적용할 때만 반영됩니다. 검토 완료에서 취소할 수 있어요.'
  if(box.open)list()
 }
 // Each example votes only once. Similar scores for different classes abstain.
 function predict(){
  const oldSuggestion=selected&&suggested(selected)
  learned.clear()
  const votes=new Map()
  for(const [seed,edges] of cache){
   const id=manualUcs[seed.p]
   if(!classes.has(id))continue
   for(const [index,score] of edges){
    const x=all[index]
    if(!x||done(x))continue
    if(!votes.has(x))votes.set(x,new Map())
    const byCode=votes.get(x)
    if(!byCode.has(id))byCode.set(id,{code:id,score:0,count:0,seed})
    const vote=byCode.get(id)
    vote.count++
    if(score>vote.score){vote.score=score;vote.seed=seed}
   }
  }
  for(const [x,byCode] of votes){
   const rank=v=>v.score+Math.min(0.045,(v.count-1)*0.015)
   const [first,next]=[...byCode.values()].sort((a,b)=>rank(b)-rank(a))
   if(first.code!==x.auto&&(!next||rank(first)-rank(next)>=0.035))learned.set(x,first)
  }
  if(selected&&!custom&&oldSuggestion!==suggested(selected))choose(selected)
  update()
 }
 async function train(){
  if(!learning||busy){predict();return}
  busy=true;failed=false
  const attempted=new Set()
  predict()
  try{
   while(true){
    const seeds=all.filter(x=>manualUcs[x.p]&&!cache.has(x)&&!attempted.has(x)).slice(0,16)
    if(!seeds.length)break
    for(const seed of seeds){
     attempted.add(seed)
     try{
      const r=await fetch('/similar/'+seed.id+'?focus=learn')
      if(!r.ok)throw Error()
      cache.set(seed,await r.json())
     }catch{failed=true}
    }
   }
  }finally{busy=false;predict()}
 }
 function edit(x,id,keep=false){
  const before=manualUcs[x.p], previous=kept[x.p]
  if(id)manualUcs[x.p]=id
  else delete manualUcs[x.p]
  if(keep)kept[x.p]=x.auto
  else delete kept[x.p]
  try{
   localStorage.setItem(storeKey('reviewKept'),JSON.stringify(kept))
   localStorage.setItem(storeKey('foleyUcs'),JSON.stringify(manualUcs))
  }catch{
   if(before)manualUcs[x.p]=before
   else delete manualUcs[x.p]
   if(previous!==undefined)kept[x.p]=previous
   else delete kept[x.p]
   try{localStorage.setItem(storeKey('reviewKept'),JSON.stringify(kept))}catch{}
   alert('브라우저 저장 공간을 확인해 주세요. 분류를 저장하지 못했습니다.')
   return false
  }
  if(box.open){changed=true;if(x===selected)choose(x)}
  train()
  return true
 }
 function list(){
  const query=$('revQuery').value.trim().toLowerCase()
  const previousIndex=visible.indexOf(selected)
  visible=queues[tab].filter(x=>x.p.toLowerCase().includes(query))
  if(!visible.includes(selected))choose(visible[Math.min(visible.length-1,Math.max(0,previousIndex))])
  const el=$('revList'),top=el.scrollTop
  el.replaceChildren()
  if(!visible.length)el.textContent=query?'일치하는 파일이 없어요.':tab==='learn'?'비슷한 교정 사례가 아직 없어요.':tab==='pending'?'검토할 항목이 없어요.':'아직 항목이 없어요.'
  for(const x of visible.slice(0,limit)){
   const b=document.createElement('button'),name=document.createElement('span'),note=document.createElement('small')
   name.textContent=x.file;note.textContent=reason(x)+' · '+(code(x)||'미분류')+(!done(x)&&suggested(x)?' → '+suggested(x):'')
   b.append(name,note);b.title=x.p;b.setAttribute('aria-pressed',String(x===selected))
   b.onclick=()=>{choose(x);list();play(false)}
   el.append(b)
  }
  if(limit<visible.length){
   const more=document.createElement('button');more.textContent='80개 더 보기'
   more.onclick=()=>{limit+=80;list()};el.append(more)
  }
  el.scrollTop=top
  if(selected)explain()
 }
 function options(){
  const q=$('revSearch').value.trim().toLowerCase(), select=$('revCode')
  select.replaceChildren()
  if(!q)select.add(new Option('분류를 선택하세요',''))
  for(const [id,c] of classes)if(q.split(/\s+/).every(w=>c.text.includes(w)))select.add(new Option(c.title,id))
  if(!q&&selected)select.value=manualUcs[selected.p]||suggested(selected)||''
  if(!select.length)select.add(new Option('검색 결과 없음',''))
  $('revApply').disabled=!select.value
 }
 function src(x){return '/play/'+x.id+(typeof cfg==='undefined'?'':'?library='+cfg.library)}
 function play(compare){
  const x=compare?learned.get(selected)?.seed:selected
  if(!x)return
  comparing=compare;audio.src=src(x)
  $('revCompare').textContent=compare?'선택한 소리 듣기':'기준음 듣기'
  audio.play().catch(e=>{if(e.name!=='AbortError')$('revStatus').textContent='재생할 수 없는 파일입니다.'})
 }
 function choose(x){
  audio.pause();audio.removeAttribute('src');audio.load()
  selected=x;comparing=false;custom=false
  $('revDetail').hidden=!x
  if(!x)return
  audio.src=src(x)
  $('revCompare').textContent='기준음 듣기'
  $('revName').textContent=x.file;$('revPath').textContent=x.p
  $('revSearch').value='';options()
 }
 function explain(){
  const x=selected,v=learned.get(x)
  $('revCurrent').textContent='자동 · '+ucsTitle(x.auto)+' ('+x.evidence+')'
  $('revWhy').textContent=manualUcs[x.p]?'내 분류 · '+ucsTitle(code(x)):done(x)?'기존 분류 유지':
   v?'추천 · '+ucsTitle(v.code)+'  /  유사도 '+v.score.toFixed(2)+' · 교정 사례 '+v.count+'개  /  기준음 '+v.seed.file:
   hints.has(x)?'소리 분석 · '+ucsTitle(hints.get(x))+'  /  '+(x.auto?'기존 분류와 다른 계열로 들려요.':'분류 후보예요.'):
   x.auto?'직접 분류를 지정하면 비슷한 소리의 추천에 반영됩니다.':'분류 근거가 부족해요. 소리를 듣고 분류를 선택해 주세요.'
  $('revCompare').hidden=!v
  $('revKeep').hidden=done(x)
  $('revReset').hidden=!done(x)
  if(!custom&&!done(x)&&!$('revCode').value&&suggested(x))options()
 }
 function resetList(){
  limit=80;selected=null;$('revList').scrollTop=0;update()
 }
 for(const t of tabs)t.onclick=()=>{tab=t.dataset.tab;$('revQuery').value='';resetList()}
 $('revQuery').oninput=resetList
 $('revSearch').oninput=()=>{custom=true;options()}
 $('revCode').onchange=()=>{custom=true;$('revApply').disabled=!$('revCode').value}
 $('revCompare').onclick=()=>play(!comparing)
 $('revKeep').onclick=()=>edit(selected,'',true)
 $('revApply').onclick=()=>{if($('revCode').value)edit(selected,$('revCode').value)}
 $('revReset').onclick=()=>edit(selected,'')
 $('reviewOpen').onclick=()=>{
  a.pause();audio.volume=a.volume;box.showModal()
  tab=queues.pending.length?'pending':'all';$('revQuery').value='';resetList()
  if(failed)train()
 }
 $('revClose').onclick=()=>box.close()
 box.onclose=()=>{audio.pause();if(changed){refreshUcs();sidebar();filter();changed=false}}
 return {edit,init(data){
  learning=!!data.learning
  for(const [i,id] of Object.entries(data.review||{}))hints.set(all[i],id)
  $('reviewOpen').disabled=false;train()
 }}
})()
