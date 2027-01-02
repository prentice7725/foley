// 프로젝트별로 후보 소리를 모아 두는 컬렉션. 서버가 돌려준 목록만 화면에 반영한다.
const collections=(()=>{
 const picker=$('collectBox'),manager=$('colBox'),PREFIX='\0컬렉션:'
 let items=[],busy=false,target=null,recent=null
 const key=c=>PREFIX+c.id
 const find=k=>items.find(c=>key(c)===k)
 const has=(c,x)=>c.paths.has(x.p)
 const holding=x=>items.filter(c=>has(c,x))
 const receive=list=>{items=list.map(c=>({...c,paths:new Set(c.paths)}))}
 async function load(){receive(await preferences.request('collections',{action:'list'}))}
 function button(){
  const names=cur?holding(cur).map(c=>c.name):[]
  $('collect').disabled=!cur
  $('collect').classList.toggle('held',!!names.length)
  $('collect').title=names.length?'담긴 컬렉션 · '+names.join(', '):'컬렉션에 담기 (C)'
 }
 async function change(body,status){
  if(busy)return false
  busy=true;status.textContent=''
  try{
   receive(await preferences.request('collections',body))
   return true
  }catch(e){
   status.textContent='저장하지 못했습니다. '+e.message
   return false
  }finally{
   busy=false
   if(status.textContent)await load().catch(()=>{})
   sidebar();refreshList();button()
  }
 }
 function rows(){
  $('collectList').replaceChildren(...items.map((c,i)=>{
   const label=document.createElement('label'),box=document.createElement('input'),name=document.createElement('span'),count=document.createElement('em')
   box.type='checkbox';box.checked=has(c,target);box.dataset.id=c.id
   name.className='clip';name.textContent=c.name;name.title=c.name
   count.textContent=c.paths.size.toLocaleString()
   box.onchange=()=>set(c,box.checked)
   label.append(box,name,count)
   if(i<9){const k=document.createElement('kbd');k.textContent=i+1;label.append(k)}
   return label
  }))
  $('collectHelp').hidden=!items.length
 }
 const focus=id=>$('collectList').querySelector('[data-id="'+id+'"]')?.focus()
 async function set(c,on){
  const ok=await change({action:on?'add':'remove',id:c.id,path:target.p},$('collectStatus'))
  if(ok)recent=c.id
  rows();focus(c.id)
  return ok
 }
 function open(){
  if(!cur)return
  target=cur
  $('collectSound').textContent=target.file;$('collectStatus').textContent='';$('newCollection').value=''
  rows();picker.showModal()
  if(items.length)focus((items.find(c=>c.id===recent)||items[0]).id)
  else $('newCollection').focus()
 }
 $('collect').onclick=open
 $('collectClose').onclick=()=>picker.close()
 $('collectForm').onsubmit=async e=>{
  e.preventDefault()
  const name=$('newCollection').value.trim()
  if(!name)return
  const before=new Set(items.map(c=>c.id))
  if(!await change({action:'create',name,path:target.p},$('collectStatus'))){rows();return}
  recent=items.find(c=>!before.has(c.id))?.id
  $('newCollection').value='';rows();focus(recent)
 }
 // 숫자 키는 한 번에 담거나 빼고 닫는다. 이름을 입력하는 중에는 쓰지 않는다.
 picker.onkeydown=async e=>{
  if(e.isComposing||e.ctrlKey||e.metaKey||e.altKey||e.target===$('newCollection'))return
  // 바깥의 단축키 처리로 넘어가면 방금 닫은 창이 다시 열린다.
  if(e.key.toLowerCase()==='c'){e.preventDefault();e.stopPropagation();picker.close();return}
  const c=/^[1-9]$/.test(e.key)&&items[e.key-1]
  if(!c||e.repeat)return
  e.preventDefault()
  if(await set(c,!has(c,target)))picker.close()
 }
 // 여러 소리를 한 번에 담는다. 같은 이름의 컬렉션이 있으면 거기에 더한다.
 async function gather(name,list,status){
  const same=()=>items.find(c=>c.name.toLowerCase()===name.normalize('NFC').toLowerCase())
  const old=same(),paths=[...new Set(list.map(x=>x.p))]
  if(!await change(old?{action:'add',id:old.id,paths}:{action:'create',name,paths},status))return null
  return same()
 }
 let editing=null
 function manage(c){
  editing=c
  $('colTitle').textContent=c?'컬렉션 관리':'새 컬렉션'
  $('colName').value=c?.name||'';$('colDelete').hidden=!c;$('colStatus').textContent=''
  $('colSave').textContent=c?'이름 저장':'만들기'
  manager.showModal();$('colName').select()
 }
 $('colNew').onclick=()=>manage(null)
 $('colEdit').onclick=()=>{const c=find(cat);if(c)manage(c)}
 $('colCancel').onclick=()=>manager.close()
 $('colForm').onsubmit=async e=>{
  e.preventDefault()
  const name=$('colName').value.trim()
  if(!name)return
  if(await change(editing?{action:'rename',id:editing.id,name}:{action:'create',name},$('colStatus')))manager.close()
 }
 $('colDelete').onclick=async()=>{
  if(!confirm('‘'+editing.name+'’ 컬렉션을 삭제할까요? 원본 파일과 즐겨찾기, 태그는 그대로 남습니다.'))return
  if(await change({action:'delete',id:editing.id},$('colStatus')))manager.close()
 }
 return {load,find,button,open,key,gather,all:()=>items,dialogOpen:()=>picker.open||manager.open}
})()
