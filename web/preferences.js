// The database is authoritative. Old browser records are read only for migration.
const preferences=(()=>{
 const kept=Object.create(null)
 const savedTags=Object.create(null)
 const manualUcs=Object.create(null)
 const fav=new Set()
 const pending=new Set()
 const wellFormed=t=>!/\p{Surrogate}/u.test(t)
 function previous(categories){
  const entries=Object.create(null)
  const codes=new Set(categories.map(row=>row[0]))
  function read(key,raw=false){
   try{
    const value=localStorage.getItem(key)
    return raw?value:JSON.parse(value||'null')
   }catch{
    console.warn('이전 브라우저 기록을 읽지 못했습니다.',key)
    return null
   }
  }
  const scoped=k=>'foley.'+cfg.library+'.'+k
  const legacy=cfg.importLegacy&&!read(scoped('legacyImported'),true)
  function collect(ucs,tags,kept,favorites){
   const item=p=>entries[p]??={}
   for(const [p,value] of Object.entries(kept||{}))if(value===''||codes.has(value))item(p).review={kept:value}
   for(const [p,value] of Object.entries(ucs||{}))if(codes.has(value))item(p).review={ucs:value}
   for(const [p,value] of Object.entries(tags||{})){
    if(Array.isArray(value)&&value.length&&value.length<=150&&
       value.every(t=>typeof t==='string'&&t.length&&t.length<=150&&wellFormed(t)))item(p).tags=value
   }
   if(Array.isArray(favorites))for(const p of favorites)if(typeof p==='string')item(p).favorite=true
  }
  if(legacy)collect(read('foleyUcs'),read('foleyTags'),read('reviewKept'),read('foley'))
  const [ucs,tags,kept,favorites]=['foleyUcs','foleyTags','reviewKept','fav'].map(k=>read(scoped(k)))
  collect(ucs,tags,kept,favorites)
  // Only a readable record can show that an older snapshot value was removed.
  const record=v=>!!v&&typeof v==='object'&&!Array.isArray(v)
  const complete=[]
  if(record(ucs))complete.push('review')
  if(record(tags))complete.push('tags')
  if(Array.isArray(favorites))complete.push('favorite')
  return {entries,complete}
 }
 async function request(action,body){
  const response=await fetch('/preferences/'+action,{
   method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({library:cfg.library,...body})
  })
  if(!response.ok)throw Error(response.status===409?action==='collections'?'같은 이름이 있거나 다른 창에서 컬렉션이 바뀌었습니다.':'다른 창에서 기록이 바뀌었습니다. 새로고침 후 다시 시도하세요.':'로컬 DB를 확인하세요.')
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
 async function load(categories){
  const data=await request('load',previous(categories))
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
  if(fields.tags?.some(t=>!wellFormed(t))){
   alert('저장하지 못했습니다. 태그에 깨진 문자가 있습니다. 해당 문자를 지우고 다시 입력하세요.')
   return false
  }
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
 return {kept,savedTags,manualUcs,fav,load,save,request}
})()
const {savedTags,manualUcs,fav}=preferences
