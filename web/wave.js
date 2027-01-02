// 재생 중인 소리의 파형. 클릭하면 이동하고 드래그하면 구간을 선택한다.
const wave=(()=>{
 const canvas=$('waveform'),ctx=canvas.getContext('2d'),note=$('waveNote')
 const BINS=2400,cache=new Map()
 // 디코딩한 PCM이 메모리를 지나치게 쓰지 않도록 긴 파일은 파형을 생략한다.
 const MAX_WAV=80*1024**2,MAX_COMPRESSED=12*1024**2,MAX_SECONDS=600
 let current=null,peaks=null,length=0,region=null,drag=null,loop=false
 let job=null,want=null,frame=0,w=1,h=1
 const duration=()=>isFinite(a.duration)&&a.duration>0?a.duration:length||current?.d||0
 const clamp=(v,l,h)=>Math.max(l,Math.min(v,h))
 const clock=(t,total)=>total<10?t.toFixed(2):Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')
 function message(text){note.textContent=text;note.hidden=!text}

 async function download(response,signal){
  const wav=(response.headers.get('Content-Type')||'').includes('wav')
  const max=wav?MAX_WAV:MAX_COMPRESSED
  if(Number(response.headers.get('Content-Length'))>max)return null
  const reader=response.body.getReader(),chunks=[]
  let size=0
  while(true){
   const {done,value}=await reader.read()
   if(done)break
   size+=value.length
   if(size>max)return null
   chunks.push(value)
  }
  signal.throwIfAborted()
  return new Blob(chunks).arrayBuffer()
 }
 function measure(buffer){
  const count=Math.min(BINS,buffer.length),result=new Float32Array(count)
  let top=0
  for(let c=0;c<buffer.numberOfChannels;c++){
   const data=buffer.getChannelData(c)
   for(let i=0;i<count;i++){
    const end=Math.floor((i+1)*data.length/count)
    let value=result[i]
    for(let j=Math.floor(i*data.length/count);j<end;j++){const v=Math.abs(data[j]);if(v>value)value=v}
    result[i]=value
    if(value>top)top=value
   }
  }
  // 작은 소리도 위치를 찾을 수 있도록 가장 큰 값에 맞춰 그린다.
  if(top>1e-4)for(let i=0;i<count;i++)result[i]/=top
  else result.fill(0)
  return {peaks:result,length:buffer.duration,silent:top<=1e-4}
 }
 function show(data){
  peaks=data.peaks;length=data.length
  message(data.silent?'무음':'');tick()
 }
 async function analyze(x,controller){
  const {signal}=controller
  try{
   // 방향키로 빠르게 넘길 때 지나가는 파일은 분석하지 않는다.
   await new Promise(r=>setTimeout(r,120))
   if(signal.aborted)return
   const response=await indexFetch('/play/'+x.id,{signal})
   if(!response.ok)throw Error()
   const body=duration()>MAX_SECONDS?null:await download(response,signal)
   if(!body||duration()>MAX_SECONDS){
    controller.abort()
    if(current===x)message('긴 파일은 파형을 생략합니다. 클릭하면 재생 위치를 옮길 수 있습니다.')
    return
   }
   const rate=duration()>60?22050:44100
   const data=measure(await new OfflineAudioContext(1,1,rate).decodeAudioData(body))
   cache.set(x,data)
   if(cache.size>60)cache.delete(cache.keys().next().value)
   if(!signal.aborted&&current===x)show(data)
  }catch{
   if(!signal.aborted&&current===x)message('이 형식은 파형을 표시할 수 없습니다.')
  }
 }
 // 같은 소리를 다시 재생하면 선택한 구간을 유지한다.
 function load(x){
  if(x===current){want=region?region[0]:null;return}
  job?.abort()
  current=x;peaks=null;length=0;region=null;drag=null;want=null;sync()
  message('')
  const saved=cache.get(x)
  if(saved)show(saved)
  else{job=new AbortController();analyze(x,job)}
  tick()
 }
 function sync(){
  a.loop=loop&&!region
  $('loopWave').setAttribute('aria-pressed',String(loop))
 }
 function seek(t){
  if(!current)return false
  const total=duration()
  t=clamp(t,0,Math.max(0,total-.001))
  if(a.readyState<1){want=t;return true}
  if(!a.seekable.length||a.seekable.end(a.seekable.length-1)<=0){
   message('변환하며 재생하는 형식은 위치를 옮길 수 없습니다.')
   return false
  }
  a.currentTime=t;tick()
  return true
 }
 function play(){a.play().catch(()=>{})}
 function clear(){region=null;sync();tick()}
 function toggleLoop(){loop=!loop;sync();$('loopWave').blur()}

 function draw(){
  ctx.clearRect(0,0,w,h)
  if(!current)return
  const total=duration(),mid=h/2
  const x=t=>total?t/total*w:0
  if(region){ctx.fillStyle='#b9a5ff26';ctx.fillRect(x(region[0]),0,x(region[1])-x(region[0]),h)}
  const head=x(a.currentTime),step=3
  for(let left=0;left<w;left+=step){
   let value=0
   if(peaks){
    const end=Math.max(1,Math.ceil((left+step)/w*peaks.length))
    for(let i=Math.floor(left/w*peaks.length);i<end&&i<peaks.length;i++)if(peaks[i]>value)value=peaks[i]
   }
   const size=Math.max(1,value*(mid-3)),t=left/w*total
   const inside=!region||t>=region[0]&&t<=region[1]
   ctx.fillStyle=left<=head&&inside?'#b9a5ff':inside?'#686a80':'#3c3d4a'
   ctx.fillRect(left,mid-size,2,size*2)
  }
  if(region){ctx.fillStyle='#cbbaff';for(const t of region)ctx.fillRect(clamp(x(t)-1,0,w-2),0,2,h)}
  ctx.fillStyle='#fff';ctx.fillRect(clamp(head-.75,0,w-1.5),0,1.5,h)
 }
 function tick(){
  if(region&&!drag&&!a.paused&&a.currentTime>=region[1]){
   a.currentTime=region[0]
   if(!loop)a.pause()
  }
  const total=duration(),unit=total<10?' s':''
  $('time').textContent=clock(a.currentTime,total)+' / '+clock(total,total)+unit
  $('selection').textContent=region?'구간 '+(region[1]-region[0]).toFixed(2)+' s':''
  $('selection').hidden=!region
  canvas.setAttribute('aria-valuemax',total.toFixed(2))
  canvas.setAttribute('aria-valuenow',a.currentTime.toFixed(2))
  canvas.setAttribute('aria-valuetext',a.currentTime.toFixed(2)+'초')
  draw()
 }
 // timeupdate는 초당 몇 번뿐이라 짧은 구간의 끝을 놓친다.
 function run(){frame=0;tick();if(!a.paused&&!a.ended)frame=requestAnimationFrame(run)}
 a.addEventListener('play',()=>{if(!frame)frame=requestAnimationFrame(run)})
 a.addEventListener('timeupdate',tick)
 a.addEventListener('loadedmetadata',()=>{
  const t=want;want=null
  if(t!==null)seek(t)
  tick()
 })
 a.addEventListener('ended',()=>{
  if(!region)return
  seek(region[0])
  if(loop)play()
 })

 const at=e=>clamp(e.offsetX/w,0,1)*duration()
 function edge(e){
  if(!region)return -1
  const total=duration()
  return region.findIndex(t=>Math.abs(t/total*w-e.offsetX)<6)
 }
 canvas.onpointerdown=e=>{
  if(e.button!==0||!current||!duration())return
  canvas.setPointerCapture(e.pointerId)
  const i=edge(e)
  drag={x:e.offsetX,from:i<0?at(e):region[1-i],old:region,moved:false}
 }
 canvas.onpointermove=e=>{
  if(!drag){canvas.style.cursor=edge(e)<0?'pointer':'ew-resize';return}
  if(!drag.moved&&Math.abs(e.offsetX-drag.x)<4)return
  drag.moved=true
  region=[drag.from,at(e)].sort((p,q)=>p-q);tick()
 }
 canvas.onpointerup=e=>{
  if(!drag)return
  const {moved,old}=drag;drag=null
  if(moved){
   if(region[1]-region[0]<.02)region=old
   sync()
   if(region&&seek(region[0]))play()
   else tick()
   return
  }
  const t=at(e)
  if(region&&(t<region[0]||t>region[1]))region=null
  sync()
  if(seek(t))play()
 }
 canvas.onpointercancel=()=>{if(drag){region=drag.old;drag=null;sync();tick()}}
 $('loopWave').onclick=toggleLoop
 new ResizeObserver(()=>{
  const d=Math.min(devicePixelRatio||1,2)
  w=Math.max(1,canvas.clientWidth);h=Math.max(1,canvas.clientHeight)
  canvas.width=w*d;canvas.height=h*d;ctx.setTransform(d,0,0,d,0,0);draw()
 }).observe(canvas)
 return {load,clear,toggleLoop,selected:()=>!!region,
  nudge(direction){const d=duration();if(d)seek(a.currentTime+direction*(d<10?.1:d<60?1:5))}}
})()
