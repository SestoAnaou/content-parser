import {t,notice,locale,stageName,formatDate} from './i18n.js'
import {$,api,esc,icon,label,star,stamp,media,patch,modal,toast,loading,failure,exportsFor} from './common.js'

const fields={summary:'一句话结论',points:'核心观点',quotes:'关键数据与原话',marketing:'利益相关与营销提示',checks:'待核查清单',actions:'行动项',category:'主题分类',tags:'标签'}
// Keep the stored text intact. Only bracketed media timestamps become controls.
function noteContent(i){
  const n=i.notes
  const seekable=i.assets.frames?.length||media(i.assets.original)
  const render=value=>{
    const text=esc(value)
    if(!seekable)return text
    return text.replace(/\[((?:\d{1,3}:[0-5]\d|\d{2,5}):[0-5]\d)\]/g,(token,time)=>{
      const seconds=time.split(':').reduce((total,part)=>total*60+Number(part),0)
      if(i.duration && seconds>i.duration)return token
      return '<button class="jump" data-seek="'+seconds+'" aria-label="'+t('跳转到 {time}',{time})+'">'+time+'</button>'
    })
  }
  return '<div class="row"><h2>'+t('结构化笔记')+'</h2><button id="edit" class="small">'+icon('edit')+t('编辑')+'</button></div>'+
    '<div class="tags">'+[n.category,...new Set(n.tags)].filter((v,i,a)=>v&&a.indexOf(v)===i).map(v=>'<span>'+esc(v)+'</span>').join('')+'</div>'+
    Object.entries(fields).slice(0,6).map(([k,title])=>{
      const value=n[k],rows=Array.isArray(value)?value:[value]
      const content=!rows.length?'<small>'+t('未提取到相关信息，可手动补充。')+'</small>':k==='summary'?'<p>'+render(value)+'</p>':'<ul>'+rows.map(x=>'<li>'+render(x)+'</li>').join('')+'</ul>'
      return '<section class="'+k+'"><h3>'+t(title)+'</h3>'+content+'</section>'
    }).join('')
}
function editNotes(i){
  modal(t('编辑笔记'),'<form id="editor"><small>'+t('列表字段每行填写一条，保存后将更新本地搜索索引。')+'</small>'+
    Object.entries(fields).map(([k,name])=>{
      const val=i.notes[k]
      return '<label>'+t(name)+'<textarea name="'+k+'" rows="'+(k==='category'?1:3)+'">'+esc(Array.isArray(val)?val.join('\n'):val)+'</textarea></label>'
    }).join('')+'<p id="editError" role="alert" hidden></p><button class="primary">'+t('保存修改')+'</button></form>')
  function editorError(msg){
    $('editError').textContent=msg
    $('editError').hidden=false
  }
  $('editor').onsubmit=async e=>{
    e.preventDefault()
    const form=e.target,notes={}
    for(const [k,v] of new FormData(form))notes[k]=Array.isArray(i.notes[k])?v.split('\n').map(x=>x.trim()).filter(Boolean):v.trim()
    if(notes.tags.length>50)return editorError(t('最多填写 50 个标签'))
    form.querySelector('button').disabled=true
    try{
      const updated=await patch(i.id,{notes})
      if(!form.isConnected||location.hash!=='#item/'+i.id)return
      i.notes=updated.notes
      $('notes').innerHTML=noteContent(i)
      $('edit').onclick=()=>editNotes(i)
      $('modal').close()
      toast(t('笔记已保存'))
    }catch(err){form.querySelector('button').disabled=false;editorError(err.message)}
  }
}
function source(i){
  const a=i.assets,frames=a.frames||[],images=a.images||[]
  const thumbs=[...(a.cover&&!images.includes(a.cover)&&!frames.some(f=>f.path===a.cover)?[{path:a.cover,caption:t('封面')}]:[]),...images.map((path,k)=>({path,caption:t('图')+' '+(k+1)})),...frames.map(f=>({...f,caption:stamp(f.start)}))]
  const gallery=thumbs.length?'<button id="viewer" aria-label="'+t('放大图片')+'"><img id="hero" alt="'+t('内容预览')+'"></button><div id="strip">'+thumbs.map((pic,k)=>'<button data-pic="'+k+'"><img loading="lazy" src="'+media(pic.path)+'" alt="">'+esc(pic.caption)+'</button>').join('')+'</div>':''
  const playable=media(a.original)
  const player=playable?'<video id="player" controls preload="metadata" playsinline src="'+playable+'"></video>':''
  const downloads=[['sheet','关键帧总览'],['original','下载原文件'],['audio','分离音轨']].map(([key,text])=>media(a[key])?'<a download href="'+media(a[key])+'">'+icon('download')+t(text)+'</a>':'').join('')
  const lines=i.transcript||[],chapters=i.chapters||[]
  const transcript=lines.length?'<h3>'+t('字幕与转写')+'</h3><div class="scrollText">'+lines.map(s=>'<div class="line">'+(frames.length||playable?'<button data-time="'+Number(s.start)+'">'+stamp(s.start)+'</button>':'<small>'+stamp(s.start)+'</small>')+'<span>'+esc(s.text)+'</span></div>').join('')+'</div>':''
  const body=i.body?'<h3>'+t('原文')+'</h3><div class="scrollText body">'+esc(i.body)+'</div>':''
  const imageText=(i.image_text||[]).map((text,k)=>text?'<details><summary>'+t('图')+' '+(k+1)+' · '+t('文字识别')+'</summary><div class="body">'+esc(text)+'</div></details>':'').join('')
  const chapterList=chapters.length?'<h3>'+t('章节')+'</h3>'+chapters.map(c=>'<p>'+(typeof c==='string'?esc(c):(c.start==null?'':stamp(c.start)+'　')+esc(c.title||c.text))+'</p>').join(''):''
  $('source').innerHTML='<h2>'+t('原始内容')+'</h2>'+player+gallery+'<div class="downloads">'+downloads+'</div>'+chapterList+transcript+body+imageText+
    (gallery||transcript||body?'':'<p>'+t('未获取画面或文字，请检查字幕或本地转写模型后重试。')+'</p>')
  if(!thumbs.length&&!player)return
  function show(idx,scroll){
    const pic=thumbs[idx]
    $('hero').src=media(pic.path)
    $('viewer').onclick=()=>modal(pic.caption,'<img class="full" src="'+media(pic.path)+'" alt="'+t('内容放大图')+'">')
    const button=$('strip').children[idx]
    const old=$('strip').querySelector('.chosen')
    old?.classList.remove('chosen')
    old?.removeAttribute('aria-current')
    button.setAttribute('aria-current','true')
    button.classList.add('chosen')
    if(scroll){
      $('strip').scrollLeft=button.offsetLeft-$('strip').offsetLeft
    }
  }
  function seek(seconds,line){
    $('source').querySelector('[data-time][aria-current]')?.removeAttribute('aria-current')
    if(line){
      line.setAttribute('aria-current','true')
      const box=line.closest('.scrollText')
      const offset=line.getBoundingClientRect().top-box.getBoundingClientRect().top
      if(offset<0||offset+line.offsetHeight>box.clientHeight)box.scrollTop+=offset-box.clientHeight/2
    }
    if(playable)$('player').currentTime=seconds
    if(frames.length){
      const idx=frames.reduce((best,f,k)=>Math.abs(f.start-seconds)<Math.abs(frames[best].start-seconds)?k:best,0)
      show(thumbs.length-frames.length+idx,true)
    }
    const target=$('player')||$('viewer'),rect=target.getBoundingClientRect()
    if(rect.top<0||rect.bottom>innerHeight)target.scrollIntoView({block:'center'})
  }
  if(thumbs.length)show(0,false)
  $('source').onclick=e=>{
    const b=e.target.closest('button')
    if(!b)return
    if(b.dataset.pic!=null){
      $('source').querySelector('[data-time][aria-current]')?.removeAttribute('aria-current')
      show(Number(b.dataset.pic),false)
    }
    if(b.dataset.time!=null)seek(Number(b.dataset.time),b)
  }
  $('notes').onclick=e=>{
    const b=e.target.closest('[data-seek]')
    if(!b)return
    const seconds=Number(b.dataset.seek)
    const line=Array.from($('source').querySelectorAll('[data-time]')).find(el=>Math.floor(Number(el.dataset.time))===seconds)
    seek(seconds,line)
  }
}
const statsLabels={
  view:'播放',views:'观看',play_count:'播放',view_count:'浏览',download_count:'下载',
  like:'赞',likedCount:'赞',digg_count:'赞',favorite_count:'赞',like_count:'赞',
  comment_count:'评论',commentCount:'评论',reply:'评论',reply_count:'回复',danmaku:'弹幕',
  collectedCount:'收藏',collect_count:'收藏',favorite:'收藏',bookmark_count:'书签',coin:'投币',
  share:'分享',share_count:'分享',shareCount:'分享',retweet_count:'转帖',quote_count:'引用'
}
function statsText(stats){
  const compact=new Intl.NumberFormat(locale,{notation:'compact',maximumFractionDigits:1})
  return Object.entries(stats||{}).filter(([k,v])=>Object.hasOwn(statsLabels,k)&&v!=null&&v!=='')
    .map(([k,v])=>t(statsLabels[k])+' '+(Number.isFinite(Number(v))?compact.format(Number(v)):v))
}
let seq=0
export async function detail(id,prev,job){
  const n=++seq,root=$('detail')
  root.innerHTML=loading()
  try{
    if(!/^[a-f0-9]{32}$/.test(id))throw Error(t('条目地址无效，请返回知识库。'))
    const i=await api('items/'+id)
    if(n!==seq)return
    const link=/^https?:\/\//i.test(i.url)?'<a target="_blank" rel="noopener noreferrer" href="'+esc(i.url)+'">'+t('查看原文')+icon('external')+'</a>':''
    const meta=[label(i.platform),i.author,/^\d{4}-\d{2}-\d{2}T/.test(i.published)?formatDate(i.published):i.published,i.duration?stamp(i.duration):'']
    const stats=statsText(i.stats)
    const current=job?.item_id===i.id?job:null
    const times=Object.entries(current&&!current.cached?current.timings:i.timings||{}).map(([k,t])=>esc(stageName(k))+' '+Number(t).toFixed(2)+' s').join('　')
    root.innerHTML='<div class="row detailBar"><a href="#'+encodeURIComponent(prev)+'">'+icon('back')+t('返回')+(prev==='home'?t('工作台'):prev==='tasks'?t('任务中心'):t('知识库'))+'</a><div class="spacer"></div>'+star(i)+exportsFor([i.id])+'</div>'+
      '<h1>'+esc(i.title)+'</h1><div class="meta">'+meta.filter(Boolean).map(esc).join(' · ')+' '+link+'</div>'+
      (stats.length?'<small class="stats">'+stats.map(esc).join(' · ')+'</small>':'')+
      (times?'<details><summary>'+t('解析耗时')+(current?' · '+(current.cached?t('缓存命中')+' · ':'')+Number(current.elapsed).toFixed(2)+' s':'')+'</summary><small>'+times+'</small></details>':'')+
      (i.warnings||[]).map(w=>'<p class="warning">'+esc(notice(w))+'</p>').join('')+
      '<div class="columns"><section id="source"></section><section id="notes">'+noteContent(i)+'</section></div>'
    source(i)
    $('edit').onclick=()=>editNotes(i)
  }catch(err){if(n===seq)root.innerHTML='<a href="#library">'+icon('back')+t('返回知识库')+'</a>'+failure(err)}
}
