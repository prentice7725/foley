// The database is authoritative. Old browser records are read only for migration.
const preferences=(()=>{
 const kept=Object.create(null)
 const savedTags=Object.create(null)
 const manualUcs=Object.create(null)
 const fav=new Set()
 const pending=new Set()
 function previous(){
  const entries=Object.create(null)
  const read=key=>JSON.parse(localStorage.getItem(key)||'null')
  const scoped=k=>'foley.'+cfg.library+'.'+k
  const legacy=cfg.importLegacy&&!localStorage.getItem(scoped('legacyImported'))
  function collect(ucs,tags,kept,favorites){
   const item=p=>entries[p]??={}
   for(const [p,value] of Object.entries(kept||{}))item(p).review={kept:value}
   for(const [p,value] of Object.entries(ucs||{}))item(p).review={ucs:value}
   for(const [p,value] of Object.entries(tags||{}))item(p).tags=value
   for(const p of favorites||[])item(p).favorite=true
  }
  if(legacy)collect(read('foleyUcs'),read('foleyTags'),read('reviewKept'),read('foley'))
  collect(...['foleyUcs','foleyTags','reviewKept','fav'].map(k=>read(scoped(k))))
  return entries
 }
 async function request(action,body){
  const response=await fetch('/preferences/'+action,{
   method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({library:cfg.library,...body})
  })
  if(!response.ok)throw Error(response.status===409?'다른 창에서 기록이 바뀌었습니다. 새로고침 후 다시 시도하세요.':'로컬 DB를 확인하세요.')
  return response.json()
 }
 function apply(path,fields){
  if('favorite' in fields)fields.favorite?fav.add(path):fav.delete(path)
  if('tags' in fields){
   if(fields.tags?.length)savedTags[path]=fields.tags
   else delete savedTags[path]
  }
  if('review' in fields){
   delete manualUcs[path];delete kept[path]
   if(fields.review?.ucs)manualUcs[path]=fields.review.ucs
   if(fields.review?.kept!==undefined)kept[path]=fields.review.kept
  }
 }
 async function load(){
  let entries={}
  try{entries=previous()}catch{
   alert('예전 브라우저 기록을 읽지 못했습니다. 기존 기록은 지우지 않고 로컬 DB만 엽니다.')
  }
  const data=await request('load',{entries})
  for(const [path,fields] of Object.entries(data))apply(path,fields)
 }
 function current(path){
  return {
   favorite:fav.has(path)||null,
   tags:savedTags[path]||null,
   review:manualUcs[path]?{ucs:manualUcs[path]}:kept[path]!==undefined?{kept:kept[path]}:null
  }
 }
 async function save(path,fields){
  if(pending.has(path))return false
  const state=current(path),before={},changes={}
  for(const [key,value] of Object.entries(fields)){
   if(JSON.stringify(value)===JSON.stringify(state[key]))continue
   before[key]=state[key];changes[key]=value
  }
  if(!Object.keys(changes).length)return true
  pending.add(path)
  try{
   await request('edit',{path,before,changes})
   apply(path,changes)
   return true
  }catch(e){
   alert('저장하지 못했습니다. '+e.message)
   return false
  }finally{pending.delete(path)}
 }
 return {kept,savedTags,manualUcs,fav,load,save}
})()
const {savedTags,manualUcs,fav}=preferences
