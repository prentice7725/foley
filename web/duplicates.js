// 내용이 같은 파일을 묶어 보여 준다. 파일을 지우는 기능은 두지 않는다.
const duplicates=(()=>{
 const box=$('dupBox'),sound=new Audio()
 let groups=[],limit=40,timer=0,playingButton=null,token=0
 const size=n=>n<1024**2?Math.max(1,Math.round(n/1024)).toLocaleString()+' KB':n<1024**3?(n/1024**2).toFixed(1)+' MB':(n/1024**3).toFixed(2)+' GB'
 const wasted=g=>g[0].size*(g.length-1)
 async function request(action){
  const response=await fetch('/duplicates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({library:cfg.library,version:cfg.version,action})})
  if(!response.ok)throw Error(response.status===409?'목록이 바뀌었습니다. 새로고침해 주세요.':'서버를 확인하세요.')
  return response.json()
 }
 function stopSound(){
  sound.pause()
  if(playingButton)playingButton.innerHTML=glyph('play')
  playingButton=null
 }
 sound.onended=stopSound
 function play(x,button){
  const same=playingButton===button
  stopSound()
  if(same)return
  playingButton=button;button.innerHTML=glyph('pause')
  sound.volume=a.volume;sound.src=indexedUrl('/play/'+x.id)
  sound.play().catch(e=>{if(e.name!=='AbortError'){stopSound();$('dupStatus').textContent='재생 실패 · 파일을 옮겼거나 지웠는지 확인하세요.'}})
 }
 // 어떤 파일을 남길지 고를 수 있도록 직접 남긴 기록을 함께 보여 준다.
 function marks(x){
  const held=collections.all().filter(c=>c.paths.has(x.p)).map(c=>c.name)
  return [fav.has(x.p)&&'즐겨찾기',savedTags[x.p]&&'태그',manualUcs[x.p]&&'내 분류',held.length&&'컬렉션 '+held.join(', ')].filter(Boolean)
 }
 function reveal(x){
  box.close();$('reset').click()
  if(!view.includes(x)){$('group').checked=false;filter()}
  listen(view.indexOf(x))
 }
 function card(g){
  const el=document.createElement('section'),head=document.createElement('div'),button=document.createElement('button'),name=document.createElement('strong'),note=document.createElement('small')
  el.className='dupGroup';head.className='dupHead'
  button.innerHTML=glyph('play');button.setAttribute('aria-label','재생');button.onclick=()=>play(g[0],button)
  name.className='clip';name.textContent=g[0].file
  note.textContent=size(g[0].size)+' × '+g.length+'개'
  head.append(button,name,note);el.append(head)
  const add=x=>{
   const row=document.createElement('div'),path=document.createElement('span'),show=document.createElement('button'),copy=document.createElement('button')
   row.className='dupFile';path.textContent=x.p;row.append(path)
   for(const text of marks(x)){const m=document.createElement('em');m.textContent=text;m.title=text;m.className='clip';row.append(m)}
   show.textContent='목록에서 보기';show.onclick=()=>reveal(x)
   copy.textContent='경로 복사'
   copy.onclick=async()=>{
    try{await navigator.clipboard.writeText(cfg.root+x.p.split('\\').join(cfg.sep));copy.textContent='복사 완료';setTimeout(()=>copy.textContent='경로 복사',1200)}
    catch{$('dupStatus').textContent='경로를 복사하지 못했습니다.'}
   }
   row.append(show,copy);el.append(row)
  }
  g.slice(0,20).forEach(add)
  if(g.length>20){
   const more=document.createElement('button');more.textContent='나머지 '+(g.length-20).toLocaleString()+'개 보기'
   more.onclick=()=>{more.remove();g.slice(20).forEach(add)};el.append(more)
  }
  return el
 }
 function draw(){
  stopSound()
  const q=$('dupQuery').value.trim().toLowerCase(),list=$('dupList')
  const shown=groups.filter(g=>!q||g.some(x=>x.p.toLowerCase().includes(q)))
  list.replaceChildren(...shown.slice(0,limit).map(card))
  if(!shown.length&&groups.length)list.textContent='일치하는 파일이 없어요.'
  if(shown.length>limit){
   const more=document.createElement('button');more.textContent='40묶음 더 보기'
   more.onclick=()=>{const top=list.scrollTop;limit+=40;draw();list.scrollTop=top};list.append(more)
  }
 }
 function show(data){
  const running=data.state==='running',bar=$('dupProgress')
  bar.hidden=!running;$('dupRun').textContent=running?'중지':'다시 찾기'
  $('dupQuery').hidden=running||!groups.length
  if(running){
   if(data.total){bar.max=data.total;bar.value=data.done}else bar.removeAttribute('value')
   $('dupStatus').textContent=!data.total?'검사를 시작하고 있어요…':data.phase==='content'?'내용을 비교하고 있어요 · '+size(data.done)+' / '+size(data.total):'크기가 같은 파일을 확인하고 있어요 · '+data.done.toLocaleString()+' / '+data.total.toLocaleString()+'개'
  }else if(data.state==='done'){
   groups=data.groups.map(g=>g.map(i=>all[i]));limit=40
   $('dupCount').textContent=groups.length.toLocaleString();$('dupQuery').hidden=!groups.length
   const files=groups.reduce((n,g)=>n+g.length,0),total=groups.reduce((n,g)=>n+wasted(g),0)
   $('dupStatus').textContent=(groups.length?'같은 내용 '+groups.length.toLocaleString()+'묶음 · 파일 '+files.toLocaleString()+'개 · 겹치는 용량 '+size(total):'내용이 완전히 같은 파일이 없어요.')+(data.skipped?' · 읽지 못했거나 바뀐 파일 '+data.skipped.toLocaleString()+'개 제외':'')
   draw()
  }else $('dupStatus').textContent=data.state==='error'?'검사하지 못했습니다. 서버 창을 확인하세요.':'중지했습니다. 이미 읽은 결과는 다음에 다시 씁니다.'
 }
 async function run(action){
  const mine=++token
  clearTimeout(timer)
  try{
   const data=await request(action)
   if(mine!==token)return
   show(data)
   if(data.state==='running')timer=setTimeout(()=>run('status'),250)
  }catch(e){if(mine===token){$('dupStatus').textContent='검사하지 못했습니다. '+e.message;$('dupProgress').hidden=true;$('dupRun').textContent='다시 찾기'}}
 }
 function start(){groups=[];$('dupList').replaceChildren();stopSound();run('start')}
 $('dupOpen').onclick=()=>{a.pause();$('dupQuery').value='';box.showModal();start()}
 $('dupRun').onclick=()=>$('dupRun').textContent==='중지'?run('cancel'):start()
 $('dupQuery').oninput=()=>{limit=40;draw()}
 $('dupClose').onclick=()=>box.close()
 box.onclose=stopSound
 return {init(){$('dupOpen').disabled=false}}
})()
