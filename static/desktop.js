import {$,api,icon,platforms,label,esc,key,failure,toast} from './common.js'

export function bridge(command){
  const channel=window.webkit?.messageHandlers?.desktop
  if(!channel)return false
  channel.postMessage(command)
  return true
}
export function savePref(k,value){
  localStorage.setItem(k,value)
  bridge(k+'='+value)
}
export async function refreshCounts(){
  try{
    const {counts,favorites}=await api('overview')
    $('total').textContent=Object.values(counts).reduce((a,b)=>a+b,0)
    $('favCount').textContent=favorites
    for(const p of Object.keys(platforms))$('num-'+p).textContent=counts[p]||0
  }catch{ /* A failed request is also reported by the active view. */ }
}
const steps={identify:'识别',fetch:'抓取',download:'下载',transcribe:'转写或识图',frames:'抽帧',summarize:'生成笔记',save:'入库'}
let timer,revision=0
export async function showTasks(){
  clearTimeout(timer)
  const seq=++revision
  try{
    const rows=await api('jobs')
    if(seq!==revision||location.hash!=='#tasks')return
    const busy=rows.filter(j=>['running','queued'].includes(j.status))
    $('activeCount').textContent=busy.length||''
    $('taskList').innerHTML=rows.length?rows.map(j=>{
      const working=busy.includes(j),done=j.status==='done'
      const status={done:j.cached?'缓存命中':'已完成',failed:steps[j.stage]+'失败',cancelled:'已取消',running:steps[j.stage]+'中',queued:'排队中'}[j.status]
      const button=done?'<a href="#item/'+key(j.item_id)+'">打开笔记 '+icon('right')+'</a>':
        !working&&j.platform==='local'?'<a href="#home">重新选择文件</a>':
        '<button class="small" data-id="'+key(j.id)+'" data-action="'+(working?'cancel':'retry')+'">'+(working?'取消':'重试')+'</button>'
      return '<div class="job"><div class="row"><div class="jobName"><strong>'+esc(j.name||label(j.platform))+'</strong><small>'+esc(label(j.platform))+' · '+esc(status)+' · '+Number(j.elapsed).toFixed(2)+' 秒</small></div>'+button+'</div>'+
        (j.error?'<p class="warning">'+esc(j.error)+'</p>':'')+'</div>'
    }).join(''):'<div class="empty">'+icon('queue')+'<strong>暂无任务</strong><a href="#home">新建解析 →</a></div>'
    if(busy.length)timer=setTimeout(showTasks,1200)
    refreshCounts()
  }catch(e){$('taskList').innerHTML=failure(e)}
}
export async function showSettings(){
  const row=(name,hint,value)=>'<div><div>'+name+'<small>'+hint+'</small></div>'+value+'</div>'
  $('appearance').textContent=document.documentElement.dataset.theme==='dark'?'切换浅色':'切换深色'
  try{
    const s=await api('status')
    $('runtime').innerHTML=row('语音转写','优先使用平台字幕，无字幕时使用本地模型。',s.asr?'SenseVoiceSmall · 就绪':'未安装')+
      row('图文识别','提取图片文字并标注对应图号。',s.ocr?'Apple Vision · 就绪':'不可用')+
      row('笔记生成',s.llm?'原文将发送至已配置的服务。':'在本机摘录关键句，无需 API Key。',s.llm?'外部模型':'本地规则')+
      (s.desktop?row('知识库位置','~/Library/Application Support/拾页','<button data-cmd="folder">在访达中打开</button>')+
        row('第三方组件','查看模型和依赖的来源及许可。','<button data-cmd="licenses">查看许可</button>'):'')
  }catch(e){$('runtime').innerHTML=failure(e)}
}
export function initDesktop(){
  const marks={douyin:'♪',bilibili:'哔',youtube:'▶',x:'𝕏',xhs:'红',web:'◎',local:'▤'}
  $('originList').innerHTML=Object.entries(platforms).map(([p,title])=>'<a href="#from-'+p+'"><b class="'+p+'">'+marks[p]+'</b>'+title+'<span id="num-'+p+'"></span></a>').join('')
  $('settings').onclick=e=>{if(e.target.dataset.cmd)bridge(e.target.dataset.cmd)}
  $('appearance').onclick=()=>$('theme').click()
  $('theme').addEventListener('click',()=>{if(location.hash==='#settings')showSettings()})
  $('guide').onclick=()=>$('help').click()
  $('defaultKeep').checked=$('keep').checked=localStorage.keep==='true'
  $('defaultKeep').onchange=e=>{savePref('keep',e.target.checked);$('keep').checked=e.target.checked}
  $('quickSearch').onclick=()=>{location.hash='library';setTimeout(()=>$('filters').elements.q.focus(),50)}
  document.addEventListener('keydown',e=>{
    if((e.metaKey||e.ctrlKey)&&e.key==='k'&&!$('modal').open){e.preventDefault();$('quickSearch').click()}
  })
  $('refreshTasks').onclick=showTasks
  $('taskList').onclick=async e=>{
    const b=e.target.closest('[data-action]')
    if(!b)return
    b.disabled=true
    try{
      await api('jobs/'+b.dataset.id+'/'+b.dataset.action,{method:'POST'})
      showTasks()
    }catch(err){b.disabled=false;toast(err.message)}
  }
}
