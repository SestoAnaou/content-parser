import {t,notice,jobLabel,stageName,setLanguage,formatDate} from './i18n.js'
import {$,api,esc,key,platforms,label,media,stamp,icon,star,patch,toast,modal,loading,failure,exportsFor} from './common.js'
import {buildOrigins,initDesktop,refreshCounts,showTasks,showSettings,savePref,bridge} from './desktop.js'
import {detail} from './detail.js'

document.querySelectorAll('[data-icon]').forEach(el=>el.outerHTML=icon(el.dataset.icon))
function theme(dark){
  document.documentElement.dataset.theme=dark?'dark':'light'
  for(const b of $('appearance').children)b.setAttribute('aria-pressed',b.dataset.mode===document.documentElement.dataset.theme)
  $('theme').innerHTML=icon(dark?'sun':'moon')
}
theme(localStorage.theme?localStorage.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches)
$('theme').onclick=()=>{theme(document.documentElement.dataset.theme!=='dark');savePref('theme',document.documentElement.dataset.theme)}
$('appearance').onclick=e=>{
  const b=e.target.closest('button')
  if(b && b.dataset.mode!==document.documentElement.dataset.theme)$('theme').click()
}
$('close').onclick=()=>$('modal').close()
async function status(){
  const data=await api('status').catch(()=>null)
  $('mode').textContent=data?(data.llm?t('云端总结'):t('本地模式')):t('服务离线')
  $('status').dataset.state=data?'online':'offline'
  return data
}
status()
document.addEventListener('visibilitychange',()=>{if(!document.hidden)status()})
setInterval(()=>{if(!document.hidden)status()},30000)
$('help').onclick=$('status').onclick=async()=>{
  const s=await status()
  modal(t('使用帮助'),'<h3>'+t('解析公开内容')+'</h3><p>'+t('每行一个完整链接可批量提交，最多 20 条。粘贴链接或分享文案，按 ⌘ / Ctrl + Enter 开始。也可拖入本地视频或音频。遇到平台访问限制时，请改用有权使用的本地文件。')+'</p><h3>'+t('缓存与存储')+'</h3><p>'+t('笔记、转写和画面保存在本机。再次解析同一内容会优先读取缓存。如需更新或保留原文件，请勾选强制重新解析。')+'</p><h3>'+t('当前服务')+'</h3><p>'+(s?((s.asr?t('本地转写已就绪。'):t('未检测到本地转写模型，缺少原生字幕时，请按 README 安装模型后重新解析。'))+(s.llm?t('已启用外部模型，内容将发送到配置的服务。'):t('使用本地规则生成笔记。'))):t('请先启动本地服务。'))+'</p>')
}
function buildPlatformLabels(){
  const platform=$('filters').elements.platform.value
  $('platforms').innerHTML='<span>'+t('支持')+'</span>'+Object.keys(platforms).filter(p=>p!=='local').map(p=>'<span>'+icon(p)+label(p)+'</span>').join('')
  $('filters').elements.platform.innerHTML='<option value="">'+t('全部平台')+'</option>'+Object.keys(platforms).map(k=>'<option value="'+k+'">'+label(k)+'</option>').join('')
  $('filters').elements.platform.value=platform
}
buildPlatformLabels()
let source='text',file,identifyTimer,identifySeq=0
function switchTo(type){
  source=type
  for(const b of $('sources').children)b.setAttribute('aria-pressed',b.dataset.source===source)
  $('linkBox').hidden=source!=='text'
  $('fileBox').hidden=source!=='file'
  $('platforms').hidden=source!=='text'
  $('inputError').hidden=true
}
$('sources').onclick=e=>{const b=e.target.closest('button');if(b)switchTo(b.dataset.source)}
function inputError(message){
  $('inputError').textContent=message
  $('inputError').hidden=false
}
function choose(f){
  if(!f)return
  switchTo('file')
  file=f.size>200*1024**2?null:f
  if(!file)inputError(t('文件超过 200 MB，请压缩后重新选择。'))
  $('fileName').textContent=file?.name||t('点击选择或拖放音视频文件')
  $('fileSize').textContent=file?(file.size/1024**2).toFixed(2)+' MB · '+t('点击更换'):t('单个文件上限 200 MB')
}
$('file').onchange=e=>choose(e.target.files[0])
$('drop').onclick=()=>$('file').click()
$('composer').ondragover=e=>{
  if(!Array.from(e.dataTransfer.types).includes('Files'))return
  e.preventDefault()
  $('composer').classList.add('dragging')
}
$('composer').ondragleave=e=>{
  if(!$('composer').contains(e.relatedTarget))$('composer').classList.remove('dragging')
}
$('composer').ondrop=e=>{
  $('composer').classList.remove('dragging')
  if(!e.dataTransfer.files.length)return
  e.preventDefault()
  choose(e.dataTransfer.files[0])
}
function identify(){
  const text=$('text').value.trim(),seq=++identifySeq
  clearTimeout(identifyTimer)
  $('inputError').hidden=true
  $('identified').textContent=text?t('正在识别…'):''
  if(text.includes('\n')&&text.split(/\r?\n/).filter(Boolean).every(v=>/^https?:\/\/[^\s]+$/i.test(v.trim()))){
    $('identified').textContent=t('批量解析 · 每行一个链接，最多 20 条')
    return
  }
  if(text)identifyTimer=setTimeout(async()=>{
    const data=await api('identify?text='+key(text)).catch(()=>null)
    if(seq===identifySeq)$('identified').textContent=data?.platform?t('已识别')+' · '+label(data.platform):t('请检查文案中是否包含完整链接')
  },300)
}
$('text').oninput=identify
$('text').onkeydown=e=>{if((e.metaKey||e.ctrlKey)&&e.key==='Enter'&&!$('submit').disabled)$('composer').requestSubmit()}
$('paste').onclick=async()=>{
  if(window.shiyeDesktop){$('text').focus();$('text').select()}
  if(bridge('paste'))return
  try{$('text').value=await navigator.clipboard.readText();identify()}catch{toast(t('请在输入框内使用 ⌘ / Ctrl + V 粘贴'))}$('text').focus()}

const steps=['identify','fetch','download','transcribe','frames','summarize','save']
const seconds=t=>Number(t||0).toFixed(1)+' s'
let poll,job,lastFile
function watch(j,open=true){
  clearTimeout(poll)
  if(job?.id!==j.id && ['running','queued'].includes(j.status))showTasks()
  job=j
  const ongoing=['running','queued'].includes(j.status),done=j.status==='done'
  const name=jobLabel(j)
  $('submit').disabled=ongoing
  $('progress').hidden=false
  $('progress').innerHTML='<div class="row"><strong>'+esc(name)+' · '+seconds(j.elapsed)+'</strong>'+(done?'<a href="#item/'+key(j.item_id)+'">'+t('查看笔记')+icon('right')+'</a>':'<button class="small" id="jobAction">'+(ongoing?t('取消任务'):t('重试'))+'</button>')+'</div>'+
    (j.cached?'':'<div class="stages">'+steps.map(k=>'<div class="'+(j.stage===k?'active':j.timings?.[k]!=null?'complete':'')+'">'+stageName(k)+'<small>'+(j.timings?.[k]!=null?seconds(j.timings[k]):ongoing&&k===j.stage?'…':'—')+'</small></div>').join('')+'</div>')+
    (j.error?'<p role="alert">'+esc(notice(j.error))+'</p>':'')
  if(done){
    refreshCounts()
    if(open&&page()==='home')location.hash='item/'+key(j.item_id)
    else if(page()==='home')loadItems(true)
  }else{
    $('jobAction').onclick=()=>{
      if(!ongoing&&lastFile){
        choose(lastFile)
        $('composer').requestSubmit()
      }else updateJob(ongoing?'cancel':'retry')
    }
    if(ongoing)poll=setTimeout(()=>updateJob(''),600)
  }
}
async function updateJob(action){
  clearTimeout(poll)
  const current=job
  try{
    const j=await api('jobs/'+key(current.id)+(action?'/'+action:''),action?{method:'POST'}:{})
    if(current===job||action==='cancel'&&current.id===job?.id&&['queued','running'].includes(job.status))watch(j)
  }catch(err){
    $('submit').disabled=false
    inputError(err.message+' '+t('请重新提交。'))
    $('progress').hidden=true
  }
}
$('composer').onsubmit=async e=>{
  e.preventDefault()
  if($('submit').disabled)return
  const value=source==='file'?file:$('text').value.trim()
  if(source==='text'){
    const urls=value.split(/\r?\n/).map(v=>v.trim()).filter(Boolean)
    if(urls.length>1&&urls.every(v=>/^https?:\/\/[^\s]+$/i.test(v))){
      if(urls.length>20)return inputError(t('一次最多提交 20 个链接'))
      $('submit').disabled=true
      try{
        for(const text of new Set(urls)){
          const form=new FormData()
          form.append('text',text)
          for(const k of ['keep','force'])form.append(k,$(k).checked)
          await api('jobs',{method:'POST',body:form})
        }
        $('text').value=''
        identify()
        location.hash='tasks'
      }catch(err){inputError(err.message+' '+t('请在任务中心查看已提交的任务。'))}
      finally{$('submit').disabled=false}
      return
    }
  }
  if(!value)return inputError(source==='file'?t('请先选择本地音视频文件。'):t('请先粘贴链接或分享文案。'))
  const body=new FormData()
  lastFile=source==='file'?value:null
  body.append(source,value)
  for(const k of ['keep','force'])body.append(k,$(k).checked)
  $('inputError').hidden=true
  $('submit').disabled=true
  $('progress').hidden=false
  $('progress').textContent=source==='file'?t('正在上传本地文件…'):t('正在创建任务…')
  try{watch(await api('jobs',{method:'POST',body}))}
  catch(err){$('progress').hidden=true;$('submit').disabled=false;inputError(err.message)}
}

let items=[],seq=0,filterTimer,layout=localStorage.layout||'grid'
const selected=new Set()
const page=()=>location.hash.startsWith('#item/')?'detail':/^#(library|favorites|from-)/.test(location.hash)?'library':['#tasks','#settings'].includes(location.hash)?location.hash.slice(1):'home'
function cards(home){
  const root=$(home?'latest':'results')
  const rows=home?items.slice(0,6):items
  root.className=rows.length?home?'list':layout:''
  if(!home){
    $('count').textContent=t('{n} 条',{n:rows.length})
    for(const b of $('layouts').children)b.setAttribute('aria-pressed',b.dataset.layout===layout)
    batch()
  }
  if(!rows.length){
    const filtered=!home&&[...new FormData($('filters')).values()].some(Boolean)
    root.innerHTML='<div class="empty"><div class="emptyMark">'+icon(filtered?'search':'tray')+'</div><strong>'+(filtered?t('没有找到匹配的内容'):t('还没有解析记录'))+'</strong>'+(filtered?'<button data-reset>'+t('清空筛选')+'</button>':home?t('粘贴链接或上传文件，完成后会自动保存到这里。'):'<a href="#home">'+t('开始第一次解析')+icon('right')+'</a>')+'</div>'
    return
  }
  root.innerHTML=rows.map(i=>{
    const src=media(i.assets?.cover||i.assets?.images?.[0]||i.assets?.frames?.[0]?.path)
    const fallback=i.platform==='local'?'waveform':i.platform==='web'?'web':'doc'
    return '<article>'+(!home?'<input type="checkbox" aria-label="'+t('选择条目')+'" value="'+esc(i.id)+'" '+(selected.has(String(i.id))?'checked':'')+'>':'')+
      '<a href="#item/'+key(i.id)+'"><div class="thumb">'+(src?'<img loading="lazy" alt="" src="'+src+'">':icon(fallback))+'</div><div class="info"><strong title="'+esc(i.title)+'">'+esc(i.title||t('未命名内容'))+'</strong><small>'+[label(i.platform),i.author,i.duration?stamp(i.duration):null].filter(Boolean).map(esc).join(' · ')+'</small></div><time>'+esc(formatDate(i.created_at))+'</time></a>'+star(i)+'</article>'
  }).join('')
}
function batch(){
  $('batch').innerHTML=selected.size>250?'<small>'+t('每批最多导出 250 条')+'</small>':exportsFor([...selected])
  $('selectAll').checked=!!items.length&&selected.size===items.length
  $('selectAll').indeterminate=selected.size>0&&selected.size<items.length
}
$('results').onchange=e=>{
  if(e.target.type!=='checkbox')return
  selected[e.target.checked?'add':'delete'](e.target.value)
  batch()
}
$('selectAll').onchange=e=>{
  selected.clear()
  if(e.target.checked)items.forEach(i=>selected.add(String(i.id)))
  cards(false)
}
$('layouts').onclick=e=>{
  const b=e.target.closest('button')
  if(b){layout=b.dataset.layout;savePref('layout',layout);cards(false)}
}
$('filterToggle').onclick=()=>{$('moreFilters').hidden=!$('moreFilters').hidden;$('filterToggle').setAttribute('aria-expanded',!$('moreFilters').hidden)}
$('filters').onsubmit=e=>{e.preventDefault();loadItems(false)}
$('filters').oninput=e=>{if(e.target.name){clearTimeout(filterTimer);filterTimer=setTimeout(()=>loadItems(false),250)}}
$('filters').onreset=()=>setTimeout(()=>loadItems(false),0)
async function loadItems(home){
  const n=++seq,root=$(home?'latest':'results')
  root.className=''
  root.innerHTML=loading()
  selected.clear()
  items=[]
  batch()
  try{
    const rows=await api('items'+(home?'':'?'+new URLSearchParams(new FormData($('filters')))))
    if(seq===n){items=rows;cards(home)}
  }catch(err){if(seq===n)root.innerHTML=failure(err)}
}
document.addEventListener('click',async e=>{
  if(e.target.closest('[data-reset]')){$('filters').reset();location.hash='library'}
  if(e.target.closest('[data-reload]'))route()
  const b=e.target.closest('[data-star]')
  if(!b)return
  b.disabled=true
  try{
    const saved=await patch(b.dataset.star,{favorite:b.getAttribute('aria-pressed')!=='true'})
    b.setAttribute('aria-pressed',!!saved.favorite)
    const i=items.find(x=>x.id===saved.id)
    if(i)i.favorite=saved.favorite
    refreshCounts()
    if(page()==='library'&&$('filters').elements.favorite.checked)loadItems(false)
  }catch(err){toast(err.message)}
  finally{b.disabled=false}
})
let prev='home'
function route(){
  ++seq
  clearTimeout(filterTimer)
  $('modal').close()
  const p=page(),dest=location.hash.slice(1)||'home'
  for(const id of ['home','library','detail','tasks','settings'])$(id).hidden=p!==id
  if(p!=='detail')prev=dest
  for(const a of document.querySelectorAll('nav a,#settingsTab,#originList a')){
    if(a.hash==='#'+prev)a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  }
  if(p==='detail')detail(location.hash.slice(6),prev,job)
  else if(p==='tasks')showTasks()
  else if(p==='settings')showSettings()
  else{
    if(p==='library'){
      const f=$('filters').elements
      const from=dest.startsWith('from-')?dest.slice(5):''
      f.favorite.checked=dest==='favorites'
      f.platform.value=Object.hasOwn(platforms,from)?from:''
      $('libTitle').textContent=from?label(from):dest==='favorites'?t('我的收藏'):t('知识库')
    }
    loadItems(p==='home')
  }
  refreshCounts()
  window.scrollTo(0,0)
}
initDesktop()
$('language').onchange=event=>{
  const choice=event.target.value
  savePref('language',choice)
  setLanguage(choice)
  buildPlatformLabels()
  buildOrigins()
  refreshCounts()
  status()
  showSettings()
  if(file){const old=source;choose(file);switchTo(old)}
  if($('text').value)identify()
  if(job)watch(job,false)
  $('inputError').hidden=true
}
window.addEventListener('hashchange',route)
route()
