const atlas=(()=>{
 const root=$('atlas'),plot=$('plot'),canvas=$('field'),ctx=canvas.getContext('2d'),tip=$('tipMap'),dot=$('hoverDot')
 const oldHint=$('hint').textContent
 const colors=[
 ['발·움직임','#6ce7c0','발소리 움직임 폴리 천 스포츠'],
 ['생명·목소리','#fc91b7','동물 곤충 크리처 목소리 인체 새 군중 방귀'],
 ['자연·환경','#70b7ff','환경음 공기 날씨 비 바람 불 물 액체·진흙 식생 자연재해 눈 얼음 지열'],
 ['전투·파괴','#ff816d','무기 총기 탄환 격투 폭발 파괴 유혈 불꽃놀이'],
 ['사물·재질','#ffcc6c','금속 나무 문 창문 유리 플라스틱 사물 흙·모래 종이 암석 도자기 서랍 사슬 가죽 고무 밧줄 음식·음료'],
 ['기계·탈것','#b59afa','기계 기계장치 차량 항공기 선박 모터 기차 공구 전기 장비 로봇'],
 ['UI·전자음','#58deef','UI 비프음 종 경보 시계 통신 컴퓨터 게임 경적'],
 ['마법·디자인','#e1e977','디자인음 SF 레이저 음악 마법 만화 스윙·휙'],
 ['기타','#acbccc','']]
 const family=new Map()
 colors.forEach(([name,color,group],i)=>{
  group.split(' ').forEach(k=>family.set(k,i))
  const s=document.createElement('span'),chip=document.createElement('i')
  chip.style.background=color;s.append(chip,name);$('keyMap').append(s)
 })
 const visible=()=>!root.hidden,clamp=(v,l,h)=>Math.max(l,Math.min(v,h))
 let positions=null,points=[],locations=new Map(),shown=[],w=1,h=1,z=1,cx=.5,cy=.5,drag=null,hot=null,timer=0,frame=0,revision='',err=false
 function init(){
  indexFetch('/map.json').then(r=>r.json()).then(data=>{
   if(!data.length)throw Error('empty')
   positions=data;update();if(location.hash==='#map')switchTo(true)
  }).catch(()=>{err=true;paint()})
 }
 function clearHover(){
  clearTimeout(timer);hot=null;tip.hidden=dot.hidden=true;canvas.style.cursor='grab'
 }
 function update(){
  if(!visible())return
  clearHover()
  const key=[$('q').value,cat,$('mode').value,$('uMain').value,$('uSub').value,$('pack').value,$('duration').value,anchor?.id,semantic?.translation].join('|')
  points=[];locations.clear()
  if(positions)view.forEach((x,i)=>{
   const v=positions[x.id];if(!v)return
   const cls=classes.get(code(x)),ko=cls?cls.title.split(' / ')[0]:'기타'
   const p={x,i,u:v[0]/1e5,v:v[1]/1e5,k:family.get(ko)??8,ko}
   points.push(p);locations.set(x.id,p)
  })
  if(key!==revision){revision=key;fit()}
  controls();paint()
 }
 function controls(){
  $('locate').disabled=!locations.has(cur?.id)
  $('starMap').disabled=!cur
  const picked=cur&&fav.has(cur.p)
  $('starMap').classList.toggle('pinned',!!picked)
  $('starMap').innerHTML=glyph('star')+' 즐겨찾기'
 }
 function resize(){
  if(!visible())return
  const d=Math.min(devicePixelRatio||1,2)
  w=Math.max(1,plot.clientWidth);h=Math.max(1,plot.clientHeight)
  canvas.width=w*d;canvas.height=h*d;ctx.setTransform(d,0,0,d,0,0)
  clearHover();paint()
 }
 const sx=()=>Math.max(1,w-64)*z,sy=()=>Math.max(1,h-50)*z
 function fit(){
  cx=cy=.5;z=1
  if(points.length&&points.length<all.length*.8){
   let x0=1,y0=1,x1=0,y1=0
   for(const p of points){x0=Math.min(x0,p.u);x1=Math.max(x1,p.u);y0=Math.min(y0,p.v);y1=Math.max(y1,p.v)}
   cx=(x0+x1)/2;cy=(y0+y1)/2;z=clamp(.94/Math.max(x1-x0,y1-y0,.001),1,32)
  }
  clearHover();paint()
 }
 function paint(){if(visible()&&!frame)frame=requestAnimationFrame(render)}
 function render(){
  frame=0;if(!visible())return
  ctx.clearRect(0,0,w,h)
  const xScale=sx(),yScale=sy(),left=w/2-cx*xScale,top=h/2-cy*yScale
  const grid=45*z/2**Math.floor(Math.log2(z))
  ctx.fillStyle='#92c0dd22'
  for(let x=left%grid;x<w;x+=grid)for(let y=top%grid;y<h;y+=grid)ctx.fillRect(x,y,1.4,1.4)
  $('scaleMap').textContent=Number(z.toFixed(1))+'×'
  $('minusMap').disabled=z<=1;$('plusMap').disabled=z>=96
  const note=$('mapNote')
  shown=[]
  const buckets=colors.map(()=>[]),cells=new Map()
  for(const p of points){
   p.px=left+p.u*xScale;p.py=top+p.v*yScale
   if(p.px< -8||p.py< -8||p.px>w+8||p.py>h+8)continue
   shown.push(p);buckets[p.k].push(p)
   const k=p.ko+' '+Math.floor(p.px/102)+' '+Math.floor(p.py/70)
   let cell=cells.get(k)
   if(!cell){cell={sumX:0,sumY:0,n:0,ko:p.ko,k:p.k};cells.set(k,cell)}
   cell.sumX+=p.px;cell.sumY+=p.py;cell.n++
  }
  note.hidden=!!shown.length
  if(!shown.length)note.textContent=err?'지도 파일을 불러오지 못했어요. 서버를 종료한 뒤 PowerShell에서 .\\SoundMap.cmd --rescan을 실행하세요.':!positions?'소리 지도를 불러오는 중…':points.length?'현재 화면에 소리가 없어요. 전체 보기를 눌러 주세요.':!view.length?'검색 조건에 맞는 소리가 없어요.':'이 소리의 지도 좌표가 없어요.'
  const radius=clamp(1.5+Math.log2(z)*.69+(shown.length<500?1.65:0),1.6,7)
  ctx.globalAlpha=shown.length>4000?.78:.94
  buckets.forEach((arr,k)=>{
   ctx.fillStyle=colors[k][1]
   for(const p of arr){ctx.beginPath();ctx.arc(p.px,p.py,radius,0,Math.PI*2);ctx.fill()}
  })
  ctx.globalAlpha=1
  const used=[],seen=new Set()
  ctx.font='600 12px "Malgun Gothic",sans-serif'
  ctx.textAlign='center';ctx.textBaseline='middle'
  for(const c of [...cells.values()].sort((a,b)=>b.n-a.n)){
   if(c.n<Math.max(6,shown.length/280)||seen.has(c.ko)||c.ko==='기타'||used.length>=Math.min(16,w*h/30000))continue
   const width=ctx.measureText(c.ko).width+20
   let x=clamp(c.sumX/c.n,width/2+5,w-width/2-5),y=c.sumY/c.n
   let pos=[-30,30,-46,46].map(d=>y+d).find(ty=>ty>15&&ty<h-15&&used.every(r=>Math.abs(r.y-ty)>39||Math.abs(r.x-x)>(r.width+width)/2+34))
   if(pos==null)continue
   used.push({x,y:pos,width});seen.add(c.ko)
   ctx.fillStyle='#0a1016e6';ctx.beginPath();ctx.roundRect(x-width/2,pos-11,width,22,6);ctx.fill()
   ctx.fillStyle=colors[c.k][1];ctx.fillText(c.ko,x,pos)
  }
  function ring(p,r,color){
   ctx.beginPath();ctx.arc(p.px,p.py,r,0,Math.PI*2);ctx.strokeStyle=color;ctx.lineWidth=1.7;ctx.stroke()
  }
  for(const p of shown)if(fav.has(p.x.p))ring(p,radius+2,'#ffe4a2')
  marker()
 }
 function marker(){
  const active=locations.get(cur?.id),el=$('activeMapDot')
  el.hidden=!active
  if(active){el.style.left=active.px+'px';el.style.top=active.py+'px'}
 }
 function zoom(f,x=w/2,y=h/2){
  clearHover()
  const u=cx+(x-w/2)/sx(),v=cy+(y-h/2)/sy()
  z=clamp(z*f,1,96)
  cx=clamp(u-(x-w/2)/sx(),0,1);cy=clamp(v-(y-h/2)/sy(),0,1)
  if(z===1)cx=cy=.5
  paint()
 }
 function pick(x,y){
  let best=null,d=144
  for(const p of shown){const r=(p.px-x)**2+(p.py-y)**2;if(r<d){d=r;best=p}}
  return best
 }
 function hover(p){
  if(p===hot)return
  clearHover();if(!p)return
  hot=p;canvas.style.cursor='pointer'
  dot.hidden=tip.hidden=false;dot.style.left=p.px+'px';dot.style.top=p.py+'px'
  const color=colors[p.k][1],s=document.createElement('small'),title=document.createElement('strong'),meta=document.createElement('small')
  s.textContent=ucsTitle(code(p.x));s.style.color=color;title.textContent=p.x.file
  meta.textContent=(p.x.d?p.x.d.toFixed(2)+'초  ·  ':'')+p.x.ext+'  ·  '+p.x.pack
  tip.replaceChildren(s,title,meta)
  tip.style.left=clamp(p.px+(p.px+tip.offsetWidth+25>w?-tip.offsetWidth-18:18),4,w-tip.offsetWidth-4)+'px'
  tip.style.top=clamp(p.py-28,4,h-tip.offsetHeight-4)+'px'
  if($('autoMap').checked)timer=setTimeout(()=>{if(visible()&&hot===p&&!drag&&(cur!==p.x||a.ended))listen(p.i)},250)
 }
 canvas.onwheel=e=>{e.preventDefault();zoom(Math.exp(clamp(-e.deltaY*.0026,-.75,.75)),e.offsetX,e.offsetY)}
 canvas.onpointerdown=e=>{
  if(e.button!==0)return
  clearHover();canvas.setPointerCapture(e.pointerId);document.activeElement.blur()
  drag={x:e.offsetX,y:e.offsetY,u:cx,v:cy,moved:false};canvas.style.cursor='grabbing'
 }
 canvas.onpointermove=e=>{
  const x=e.offsetX,y=e.offsetY
  if(!drag){hover(pick(x,y));return}
  if(Math.hypot(x-drag.x,y-drag.y)>4)drag.moved=true
  if(drag.moved){cx=clamp(drag.u-(x-drag.x)/sx(),0,1);cy=clamp(drag.v-(y-drag.y)/sy(),0,1);paint()}
 }
 canvas.onpointerup=e=>{
  if(!drag)return
  const moved=drag.moved;drag=null;canvas.style.cursor='grab'
  if(!moved){const p=pick(e.offsetX,e.offsetY);if(p){listen(p.i);hover(p);clearTimeout(timer)}}
 }
 canvas.onpointercancel=()=>{drag=null;clearHover()}
 canvas.onpointerleave=()=>{if(!drag)clearHover()}
 $('fitMap').onclick=fit
 $('plusMap').onclick=()=>zoom(1.7)
 $('minusMap').onclick=()=>zoom(1/1.7)
 $('locate').onclick=()=>{const p=locations.get(cur?.id);if(p){cx=p.u;cy=p.v;z=Math.max(9,z);clearHover();paint()}}
 $('starMap').onclick=()=>{if(cur)toggle(cur)}
 $('autoMap').onchange=()=>{$('autoMap').blur();clearHover()}
 function select(x){
  let p=locations.get(x.id)
  if(p&&(p.px<0||p.px>w||p.py<0||p.py>h)){cx=p.u;cy=p.v;paint()}
  controls();marker()
 }
 function switchTo(on){
  if(visible()===on)return
  clearHover();root.hidden=!on;$('list').hidden=on;document.body.classList.toggle('mapping',on)
  $('mapView').setAttribute('aria-pressed',String(on));$('listView').setAttribute('aria-pressed',String(!on))
  hints(on)
  if(!cur)$('info').textContent=on?'지도 위의 점을 클릭하면 바로 재생합니다':'목록을 클릭하면 바로 재생합니다'
  if(on){resize();update()}
  else{
   const i=view.indexOf(cur)
   // Jump to the selection without rendering every preceding row.
   pageStart=Math.max(0,i-40);limit=Math.max(100,i+100);draw()
   if(i>=0)$('r'+i)?.scrollIntoView({block:'nearest'})
  }
 }
 $('listView').onclick=()=>switchTo(false);$('mapView').onclick=()=>switchTo(true)
 new ResizeObserver(resize).observe(plot)
 return {init,visible,update,mark(){if(visible()){controls();paint()}},select,switchTo,reset(){revision='';fit()}}
})()
