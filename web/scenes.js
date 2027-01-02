// 장면을 바탕음, 가끔 들리는 소리, 행동 소리로 나눠 제안하고 겹쳐 들어 본다.
const scenes=(()=>{
 const box=$('sceneBox')
 const ROLES={bed:['바탕음','계속 흐르는 배경'],spot:['가끔 들리는 소리','겹쳐 들을 때 불규칙하게 나옵니다'],action:['행동 소리','겹쳐 듣기에는 넣지 않습니다']}
 const MOODS=['밤','비','폭풍','으스스한','신비로운'],EXAMPLES=['깊은 숲 호수','비 오는 밤 골목','동굴 속 던전','시끌벅적한 선술집','우주선']
 let layers=[],token=0,mixing=false,solo=null
 const between=(a,b)=>a+Math.random()*(b-a)
 const sound=l=>all[l.picks[l.at][0]]
 const found=()=>layers.filter(l=>l.picks.length)
 const chosen=()=>found().filter(l=>l.on)
 // 겹쳐 듣기: 바탕음은 반복하고, 나머지는 간격과 높이, 크기를 조금씩 바꿔 가며 들려준다.
 function halt(l){
  clearTimeout(l.timer);l.timer=0
  if(l.audio){l.audio.onended=l.audio.onerror=null;l.audio.pause();l.audio.removeAttribute('src');l.audio.load();l.audio=null}
  l.row?.classList.remove('sounding')
 }
 const level=l=>Math.min(1,a.volume*l.volume*(l.swing||1))
 function sing(l,once){
  halt(l)
  const audio=l.audio=new Audio(indexedUrl('/play/'+sound(l).id)),bed=l.role==='bed'&&!once
  const next=()=>{
   halt(l)
   if(once){if(solo===l)stopSolo()}
   else if(mixing&&l.on)wait(l,between(4,14))
  }
  const fail=()=>{
   halt(l)
   if(solo===l)stopSolo()
   $('sceneSaved').textContent='재생하지 못한 소리가 있어요 · '+sound(l).file
  }
  l.swing=once||bed?1:between(.55,1);audio.volume=level(l);audio.loop=bed
  if(!once&&!bed){audio.preservesPitch=false;audio.playbackRate=between(.94,1.06)}
  audio.onended=next;audio.onerror=fail
  l.row.classList.add('sounding')
  audio.play().catch(e=>{if(e.name!=='AbortError'&&l.audio===audio)fail()})
 }
 function wait(l,seconds){halt(l);l.timer=setTimeout(()=>sing(l),seconds*1000)}
 function enter(l){
  if(!mixing||!l.on||l.role==='action')return
  if(l.role==='bed')sing(l);else wait(l,between(.5,7))
 }
 function stopSolo(){
  const l=solo
  solo=null
  if(l){halt(l);l.play.innerHTML=glyph('play');l.play.setAttribute('aria-label',l.ko+' 듣기')}
 }
 function setMix(on){
  stopSolo();mixing=on
  for(const l of layers)halt(l)
  if(on)for(const l of found())enter(l)
  mixButton()
 }
 function mixButton(){
  $('sceneMix').innerHTML=glyph(mixing?'pause':'play')+(mixing?'겹쳐 듣기 멈춤':'겹쳐 듣기')
  $('sceneMix').setAttribute('aria-pressed',mixing)
  $('sceneMix').disabled=!chosen().some(l=>l.role!=='action')
  $('sceneSave').lastElementChild.textContent='컬렉션에 '+chosen().length+'개 담기'
  $('sceneSave').lastElementChild.disabled=!chosen().length
 }
 function listenTo(l){
  const same=solo===l
  if(mixing)setMix(false)
  stopSolo()
  if(same)return
  solo=l;l.play.innerHTML=glyph('pause');l.play.setAttribute('aria-label',l.ko+' 멈춤');sing(l,true)
 }
 function label(l){
  const x=sound(l),guess=!l.picks[l.at][1]
  l.name.textContent=x.file;l.name.title=x.p
  l.pack.textContent=(x.d?(x.d>=60?Math.floor(x.d/60)+':'+String(Math.floor(x.d%60)).padStart(2,'0'):x.d.toFixed(1)+'초')+' · ':'')+x.pack
  l.guess.hidden=!guess
  l.place.textContent=(l.at+1)+' / '+l.picks.length
 }
 function turn(l,by){
  const wasSolo=solo===l
  l.at=(l.at+by+l.picks.length)%l.picks.length;label(l)
  // 듣는 중이면 바꾼 소리를 바로 들려준다.
  if(wasSolo)sing(l,true)
  else if(mixing&&l.on&&l.role!=='action')sing(l)
  else if(!mixing){listenTo(l)}
 }
 function row(l){
  const el=l.row=document.createElement('div'),use=document.createElement('input'),play=l.play=document.createElement('button'),text=document.createElement('div'),top=document.createElement('div'),role=document.createElement('strong')
  el.className='sceneRow'
  use.type='checkbox';use.checked=l.on;use.setAttribute('aria-label',l.ko+' 사용')
  use.onchange=()=>{l.on=use.checked;el.classList.toggle('off',!l.on);if(solo!==l){halt(l);enter(l)};mixButton()}
  play.type='button';play.innerHTML=glyph('play');play.setAttribute('aria-label',l.ko+' 듣기');play.onclick=()=>listenTo(l)
  l.name=document.createElement('span');l.name.className='clip';l.pack=document.createElement('small');l.pack.className='clip'
  l.guess=document.createElement('em');l.guess.textContent='AI 추측';l.guess.title='이름이나 분류가 아니라 소리의 느낌으로 찾았습니다. 들어 보고 고르세요.'
  role.textContent=l.ko;top.className='sceneTop';top.append(role,l.guess);text.className='sceneText';text.append(top,l.name,l.pack)
  el.append(use,play,text)
  if(l.role!=='action'){
   const vol=document.createElement('input')
   vol.type='range';vol.min=5;vol.max=100;vol.value=l.volume*100;vol.title='겹쳐 들을 때 크기';vol.setAttribute('aria-label',l.ko+' 크기')
   vol.oninput=()=>{l.volume=vol.value/100;if(l.audio)l.audio.volume=level(l)}
   el.append(vol)
  }
  const pager=document.createElement('div');pager.className='scenePager';l.place=document.createElement('span')
  const arrow=(sign,by,name)=>{const b=document.createElement('button');b.type='button';b.textContent=sign;b.title=name;b.setAttribute('aria-label',l.ko+' '+name);b.disabled=l.picks.length<2;b.onclick=()=>turn(l,by);return b}
  pager.append(arrow('‹',-1,'이전 후보'),l.place,arrow('›',1,'다음 후보'));el.append(pager)
  label(l)
  return el
 }
 function draw(){
  const list=$('sceneList');list.replaceChildren()
  for(const [role,[name,note]] of Object.entries(ROLES)){
   const part=found().filter(l=>l.role===role)
   if(!part.length)continue
   const h=document.createElement('h3'),small=document.createElement('small')
   h.textContent=name;small.textContent=note;h.append(small);list.append(h,...part.map(row))
  }
  const missing=layers.filter(l=>!l.picks.length)
  if(missing.length){
   const p=document.createElement('p');p.className='sceneMissing'
   p.textContent='내 라이브러리에서 찾지 못한 소리 · '+missing.map(l=>l.ko+' ('+l.en+')').join(', ')
   list.append(p)
  }
  list.scrollTop=0;$('sceneFoot').hidden=!found().length;mixButton()
 }
 function clear(){setMix(false);layers=[];$('sceneList').replaceChildren();$('sceneFoot').hidden=true;$('sceneSaved').textContent=''}
 function examples(){
  const p=document.createElement('div');p.className='sceneExamples'
  p.append(...EXAMPLES.map(t=>{const b=document.createElement('button');b.type='button';b.textContent=t;b.onclick=()=>{$('sceneQuery').value=t;search()};return b}))
  const note=document.createElement('p');note.textContent='이런 장면으로 시작해 보세요.'
  $('sceneList').replaceChildren(note,p)
 }
 function moods(){
  const has=$('sceneQuery').value.split(/\s+/)
  for(const b of $('sceneMoods').children)b.setAttribute('aria-pressed',has.includes(b.textContent))
 }
 async function search(){
  const q=$('sceneQuery').value.trim().replace(/\s+/g,' ')
  clear();moods()
  if(!q){token++;$('sceneStatus').textContent='';examples();return}
  const mine=++token
  $('sceneStatus').textContent='장면에 맞는 소리를 찾고 있어요…'
  try{
   const response=await indexFetch('/scene?q='+encodeURIComponent(q))
   if(!response.ok)throw Error('장면을 찾지 못했습니다. 서버 창을 확인해 주세요.')
   const data=await response.json()
   if(mine!==token)return
   if(data.error)throw Error(data.error)
   const used=new Set()
   layers=data.layers.map(l=>{
    // 같은 파일이 여러 자리에 겹치지 않게 아직 쓰지 않은 후보부터 고른다.
    const at=Math.max(0,l.picks.findIndex(([id])=>!used.has(id)))
    if(l.picks.length)used.add(l.picks[at][0])
    return {...l,at,on:true,volume:l.role==='bed'?.6:.75,timer:0,audio:null}
   })
   $('sceneName').value=q.slice(0,60)
   if(!layers.length){$('sceneStatus').textContent='아는 장면 단어가 없어요. 숲, 호수, 동굴, 도시처럼 장소를 넣어 보세요.';examples();return}
   $('sceneStatus').textContent=!found().length?'이 장면에 맞는 소리가 라이브러리에 없어요.':data.scene.length&&layers[0].en?'알아들은 장면 · '+data.scene.join(' + '):'사전에 없는 장면이라 AI 문장 검색으로 찾았어요. 들어 보고 고르세요.'
   draw()
  }catch(e){if(mine===token)$('sceneStatus').textContent=e.message==='Library index changed'?'목록이 바뀌었습니다. 새로고침해 주세요.':e.message}
 }
 $('sceneMoods').append(...MOODS.map(t=>{
  const b=document.createElement('button');b.type='button';b.textContent=t;b.setAttribute('aria-pressed',false)
  b.onclick=()=>{
   const parts=$('sceneQuery').value.split(/\s+/).filter(Boolean)
   $('sceneQuery').value=(parts.includes(t)?parts.filter(x=>x!==t):[...parts,t]).join(' ');search()
  }
  return b
 }))
 $('sceneForm').onsubmit=e=>{e.preventDefault();search()}
 $('sceneQuery').oninput=moods
 $('sceneMix').onclick=()=>setMix(!mixing)
 $('sceneSave').onsubmit=async e=>{
  e.preventDefault()
  const name=$('sceneName').value.trim(),list=chosen().map(sound),status=$('sceneSaved'),button=$('sceneSave').lastElementChild
  if(!name||!list.length){$('sceneName').focus();return}
  button.disabled=true
  const c=await collections.gather(name,list,status)
  mixButton()
  if(!c)return
  const show=document.createElement('button');show.type='button';show.textContent='컬렉션 보기'
  show.onclick=()=>{box.close();$('reset').click();cat=collections.key(c);sidebar();filter()}
  status.replaceChildren('‘'+c.name+'’ 컬렉션에 담았어요. 지금 '+c.paths.size.toLocaleString()+'개가 들어 있습니다. ',show)
 }
 $('sceneOpen').onclick=()=>{
  a.pause();box.showModal()
  if(!layers.length&&!$('sceneQuery').value)examples()
  $('sceneQuery').select()
 }
 $('sceneClose').onclick=()=>box.close()
 box.onclose=()=>setMix(false)
 return {init(){$('sceneOpen').disabled=false}}
})()
