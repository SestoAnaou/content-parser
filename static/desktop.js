import {t,notice,jobLabel} from './i18n.js'
import {$,api,icon,platforms,label,esc,key,failure,toast} from './common.js'

export function bridge(command){
  if(window.shiyeDesktop){
    window.shiyeDesktop.send(command)
    return true
  }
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
let timer,revision=0
export async function showTasks(){
  clearTimeout(timer)
  const seq=++revision
  try{
    const rows=await api('jobs')
    if(seq!==revision)return
    const busy=rows.filter(j=>['running','queued'].includes(j.status))
    $('activeCount').textContent=busy.length||''
    if(busy.length)timer=setTimeout(showTasks,1200)
    refreshCounts()
    if(location.hash!=='#tasks')return
    $('taskList').innerHTML=rows.length?rows.map(j=>{
      const working=busy.includes(j),done=j.status==='done'
      const status=jobLabel(j)
      const button=done?'<a href="#item/'+key(j.item_id)+'">'+t('打开笔记')+' '+icon('right')+'</a>':
        !working&&j.platform==='local'?'<a href="#home">'+t('重新选择文件')+'</a>':
        '<button class="small" data-id="'+key(j.id)+'" data-action="'+(working?'cancel':'retry')+'">'+(working?t('取消'):t('重试'))+'</button>'
      return '<div class="job"><div class="row"><div class="jobName"><strong>'+esc(j.name||label(j.platform))+'</strong><small>'+esc(label(j.platform))+' · '+esc(status)+' · '+Number(j.elapsed).toFixed(2)+' s</small></div>'+button+'</div>'+
        (j.error?'<p class="warning">'+esc(notice(j.error))+'</p>':'')+'</div>'
    }).join(''):'<div class="empty">'+icon('queue')+'<strong>'+t('暂无任务')+'</strong><a href="#home">'+t('新建解析')+icon('right')+'</a></div>'
  }catch(e){
    if(seq!==revision)return
    $('activeCount').textContent=''
    if(location.hash==='#tasks')$('taskList').innerHTML=failure(e)
  }
}
export async function showSettings(){
  const row=(name,hint,value)=>'<div><div>'+name+'<small>'+hint+'</small></div>'+value+'</div>'
  try{
    const s=await api('status')
    $('version').textContent=s.version
    const desktop=window.shiyeDesktop
    const folder=desktop?esc(desktop.data):'~/Library/Application Support/拾页'
    const reveal=desktop?t('打开文件夹'):t('在访达中打开')
    $('runtime').innerHTML=row(t('语音转写'),t('优先使用平台字幕，无字幕时使用本地模型。'),s.asr?'SenseVoiceSmall · '+t('就绪'):t('未安装'))+
      row(t('图文识别'),t('提取图片文字并标注对应图号。'),s.ocr?esc(s.ocr_engine)+' · '+t('就绪'):t('不可用'))+
      row('TUN · fake-IP',t('仅显示本次启动后是否遇到代理虚拟地址。'),s.fake_ip_seen?t('已命中'):t('尚未命中'))+
      (s.system_proxy_seen?row(t('系统代理'),t('本次启动后已使用系统配置的本机 HTTPS 代理。'),t('已命中')):'')+
      row(t('笔记生成'),s.llm?t('原文将发送至已配置的服务。'):t('在本机摘录关键句，无需 API Key。'),s.llm?t('外部模型'):t('本地规则'))+
      (s.desktop?row(t('知识库位置'),folder,'<button data-cmd="folder">'+reveal+'</button>')+
        row(t('第三方组件'),t('查看模型和依赖的来源及许可。'),'<button data-cmd="licenses">'+t('查看许可')+'</button>'):'')
  }catch(e){$('runtime').innerHTML=failure(e)}
}
export function buildOrigins(){
  $('originList').innerHTML=Object.keys(platforms).map(p=>'<a href="#from-'+p+'">'+icon(p)+label(p)+'<span id="num-'+p+'"></span></a>').join('')
}
export function initDesktop(){
  buildOrigins()
  $('settings').onclick=e=>{if(e.target.dataset.cmd)bridge(e.target.dataset.cmd)}
  function collapseOrigins(collapsed){
    $('originList').hidden=collapsed
    $('toggleOrigins').setAttribute('aria-expanded',!collapsed)
  }
  collapseOrigins(localStorage.originsCollapsed==='true')
  $('toggleOrigins').onclick=()=>{
    collapseOrigins(!$('originList').hidden)
    savePref('originsCollapsed',$('originList').hidden)
  }
  $('guide').onclick=()=>$('help').click()
  $('defaultKeep').checked=$('keep').checked=localStorage.keep==='true'
  $('defaultKeep').onchange=e=>{savePref('keep',e.target.checked);$('keep').checked=e.target.checked}
  $('quickSearch').onclick=()=>{location.hash='library';setTimeout(()=>$('filters').elements.q.focus(),50)}
  function menuAction(action){
    if($('modal').open)return
    if(action==='help')return $('help').click()
    if(action==='search')return $('quickSearch').click()
    if(action==='new'){
      location.hash='home'
      document.querySelector('[data-source=text]').click()
      setTimeout(()=>$('text').focus(),50)
    }else if(['home','library','tasks','settings'].includes(action)){
      location.hash=action
    }
  }
  window.shiyeDesktop?.onAction(menuAction)
  document.addEventListener('keydown',e=>{
    if($('modal').open||e.altKey||e.shiftKey)return
    const key=e.key.toLowerCase()
    if(e.ctrlKey||e.metaKey){
      const action=key==='k'?'search':window.shiyeDesktop&&({n:'new',1:'home',2:'library',3:'tasks',',':'settings'})[key]
      if(action){e.preventDefault();menuAction(action)}
    }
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
