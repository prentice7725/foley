const manualUcs=JSON.parse(localStorage.getItem(storeKey('foleyUcs'))||'{}')
let classes=new Map(),groupsUcs=new Map(),semantic=null,resultRank=new Map(),serial=0
function code(x){return manualUcs[x.p]||x.auto}
function ucsTitle(k){const c=classes.get(k);return c?c.title:'미분류'}
function ucsSearch(x,t){return (classes.get(code(x))?.text||'').includes(t)}
function matchesUcs(x){
 const main=$('uMain').value,sub=$('uSub').value
 if(!main)return true
 const k=code(x)
 return main==='?'?!k:sub?k===sub:classes.get(k)?.main===main
}
function setupUcs(data){
 $('uStats').textContent='CLAP '+data.count.toLocaleString()+'개'
 for(const [id,main,sub,ko,subKo] of data.categories){
  let title=ko+' / '+subKo+' · '+id+' · '+sub
  classes.set(id,{main,sub:subKo+' / '+sub,title,text:(title+' '+main).toLowerCase()})
  if(!groupsUcs.has(main))groupsUcs.set(main,{ko,codes:[]})
  groupsUcs.get(main).codes.push(id)
 }
 all.forEach((x,i)=>{[x.auto,x.evidence]=data.items[i]})
 $('ucsEdit').add(new Option('자동',''))
 for(let [main,{ko,codes}] of [...groupsUcs].sort((a,b)=>a[1].ko.localeCompare(b[1].ko,'ko'))){
  let group=document.createElement('optgroup');group.label=ko+' · '+main
  for(let id of codes)group.append(new Option(ucsTitle(id),id))
  $('ucsEdit').append(group)
 }
 refreshUcs()
}
function refreshUcs(){
 let main=$('uMain').value,sub=$('uSub').value
 const counts=new Map()
 for(let x of all){let id=code(x);counts.set(id,(counts.get(id)||0)+1)}
 $('uMain').replaceChildren(new Option('UCS 전체',''))
 for(const [name,g] of [...groupsUcs].sort((a,b)=>a[1].ko.localeCompare(b[1].ko,'ko'))){
  let n=g.codes.reduce((a,c)=>a+(counts.get(c)||0),0)
  $('uMain').add(new Option(g.ko+' · '+name+'  ('+n+')',name))
 }
 $('uMain').add(new Option('미분류  ('+(counts.get('')||0)+')','?'))
 setUcs(main,sub)
}
function setUcs(main,sub){
 $('uMain').value=main
 $('uSub').replaceChildren(new Option('모든 세부 분류',''))
 $('uSub').disabled=!groupsUcs.has(main)
 if(!$('uSub').disabled){
  const freq=new Map()
  for(let x of all)freq.set(code(x),(freq.get(code(x))||0)+1)
  for(let id of groupsUcs.get(main).codes)$('uSub').add(new Option(classes.get(id).sub+' · '+id+'  ('+(freq.get(id)||0)+')',id))
  $('uSub').value=sub
 }
}
$('uMain').onchange=()=>{setUcs($('uMain').value,'');$('uMain').blur();filter()}
$('uSub').onchange=()=>{$('uSub').blur();filter()}
function clearSentence(){
 serial++;semantic=null;resultRank.clear()
 $('semanticInfo').hidden=true
 $('sort').disabled=!!anchor;$('meaning').disabled=false
}
function restoreSentence(data){
 clearSentence()
 if(!data)return
 semantic=data
 const pure=$('queryMode').selectedIndex
 resultRank=new Map((pure?data.pure:data.ids).map((id,index)=>[id,index]))
 $('sort').disabled=true;$('semanticInfo').hidden=false
 $('semanticInfo').textContent=[data.translation?'번역 · '+data.translation:'',data.hint?'보완 · '+data.hint:'','상위 500개까지 표시　Esc 해제'].filter(Boolean).join('　 /　')
}
async function sentenceSearch(){
 const q=$('q').value.trim()
 if(!q){$('q').focus();return}
 if(anchor)clearSimilar()
 clearSentence()
 const seq=serial
 $('semanticInfo').hidden=false;$('semanticInfo').textContent='CLAP으로 비슷한 소리를 찾고 있어요…'
 $('meaning').disabled=true
 try{
  const response=await fetch('/meaning?q='+encodeURIComponent(q))
  if(!response.ok)throw new Error('문장 검색을 실행하지 못했어요. 서버 창을 확인해 주세요.')
  const data=await response.json()
  if(seq!==serial)return
  if(data.error)throw new Error(data.error)
  restoreSentence(data);$('q').blur();$('meaning').blur();filter()
 }catch(e){if(seq===serial){$('semanticInfo').textContent=e.message;$('meaning').disabled=false;filter()}}
}
$('meaning').onclick=sentenceSearch
$('queryMode').onchange=()=>{$('queryMode').blur();if(semantic){restoreSentence(semantic);filter()}}
