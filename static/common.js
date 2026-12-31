import {t,notice,locale} from './i18n.js'
// Only static, local SVG paths. Content returned by adapters is always escaped.
const paths = {
  douyin:'M10 12a4.5 4.5 0 1 0 3 4.3V3h2a6 6 0 0 0 6 5v2a9 9 0 0 1-6-2',
  bilibili:'M8 3l3 3m5-3-3 3M6 6h12q4 0 4 4v6q0 4-4 4H6q-4 0-4-4v-6q0-4 4-4zM8 11v3m8-3v3',
  youtube:'M6 5h12q4 0 4 4v6q0 4-4 4H6q-4 0-4-4V9q0-4 4-4zM10 9l5 3-5 3z',
  x:'M4 4h4l12 16h-4zM4 20l7-8m2-2 6-6',
  xhs:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  web:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0M2.5 12h19M12 2.5q-8 9.5 0 19 8-9.5 0-19',
  local:'M2 7q0-2 2-2h6l2 2h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2zM2 10h20',
  waveform:'M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4',
  tray:'M3 13l4-9h10l4 9v6q0 1-1 1H4q-1 0-1-1zM3 13h5l2 3h4l2-3h5',
  download:'M12 3v12m-5-5 5 5 5-5M3 16v3q0 2 2 2h14q2 0 2-2v-3',
  queue:'M9 6h12M9 12h12M9 18h12M3 5l1 1 2-2M3 11l1 1 2-2M4 18h.5',
  gear:'M10 3h4l.7 2.1 2 .9 2.1-1 2.1 3.5-1.6 1.6v3.8l1.6 1.6-2.1 3.5-2.1-1-2 .9L14 21h-4l-.7-2.1-2-.9-2.1 1-2.1-3.5 1.6-1.6v-3.8L3.1 8.5 5.2 5l2.1 1 2-.9z M15.3 12a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 0 1 6.6 0',
  scan:'M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3m0 8v3q0 2-2 2h-3m-8 0H5q-2 0-2-2v-3M3 12h18',
  books:'M3 4h4v16H3zM10 4v16m4-15 4-1 4 15-4 1z',
  link:'M10 13a5 5 0 0 0 7 .3l3-3a5 5 0 0 0-7-7L11.5 5M14 11a5 5 0 0 0-7-.3l-3 3a5 5 0 0 0 7 7l1.5-1.7',
  upload:'M12 16V3m-5 5 5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  clipboard:'M8 5H6q-2 0-2 2v13q0 2 2 2h12q2 0 2-2V7q0-2-2-2h-2M8 3h8v4H8z',
  arrow:'M3 12h17m-7-7 7 7-7 7', right:'m9 6 6 6-6 6', back:'m10 5-7 7 7 7M3 12h18',
  clock:'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M12 7v5l3 2',
  moon:'M21 13A9 9 0 1 1 11 3a8 8 0 0 0 10 10z',
  sun:'M17 12a5 5 0 1 1-5-5 5 5 0 0 1 5 5M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4',
  help:'M22 12a10 10 0 1 1-10-10 10 10 0 0 1 10 10M9 9a3 3 0 1 1 4 3q-1 .5-1 2m0 3h.01',
  search:'M18 10.5A7.5 7.5 0 1 1 10.5 3a7.5 7.5 0 0 1 7.5 7.5M16 16l5 5',
  filter:'M3 6h4m4 0h10M7 4h4v4H7zM3 17h10m4 0h4m-8-2h4v4h-4z',
  plus:'M12 4v16M4 12h16',close:'M5 5l14 14M19 5 5 19',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  list:'M3 5h1m4 0h13M3 12h1m4 0h13M3 19h1m4 0h13',
  star:'m12 2 3 6.5 7 1-5 5 1.2 7-6.2-3.4-6.2 3.4 1.2-7-5-5 7-1z',
  edit:'M14 5l5 5M3 21l5-1L21 7l-4-4L4 16zM13 21h8',
  external:'M14 3h7v7m0-7L10 14M9 4H5q-2 0-2 2v13q0 2 2 2h13q2 0 2-2v-4',
  doc:'M5 2h10l4 4v16H5zM9 11h6m-6 5h4M14 2v5h5',
  image:'M3 4h18v16H3zM3 17l6-6 4 4 3-3 5 5M16 8h.01',
  check:'m4 12 5 5L20 6',
}
export const icon = name => '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[name]+'"/></svg>'
export const $ = id => document.getElementById(id)
export const platforms = {douyin:'抖音',bilibili:'哔哩哔哩',youtube:'YouTube',x:'X',xhs:'小红书',web:'网页',local:'本地文件'}
export const esc = val => String(val??'').replace(/[<>&"']/g, ch => '&#'+ch.charCodeAt(0)+';')
export const key = val => encodeURIComponent(String(val)).replaceAll("'",'%27')
export const label = p => Object.hasOwn(platforms,p) ? t(platforms[p]) : t('其他')
export const media = url => typeof url === 'string' && url.startsWith('/media/') && !url.includes('..') ? esc(url) : ''
export const stamp = t => {
  const s=Math.max(0, Math.floor(Number(t)||0))
  return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].slice(s<3600?1:0).map(x=>String(x).padStart(2,'0')).join(':')
}
export async function api(path,options={}) {
  const r=await fetch('/api/'+path,options)
  const data=await r.json().catch(()=>null)
  if (!r.ok || !data) throw Error(typeof data?.detail==='string'?notice(data.detail):t('请求失败，请检查本地服务后重试。'))
  return data
}
export const patch = (id,changes)=>api('items/'+key(id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(changes)})
export const star = item => '<button class="icon star" title="'+t('切换收藏')+'" aria-label="'+t('收藏')+'" aria-pressed="'+!!item.favorite+'" data-star="'+esc(item.id)+'">'+icon('star')+'</button>'
export const exportsFor = ids => ids.length ? ['md','json'].map(f=>'<a class="button small" download href="/api/export?ids='+ids.map(key).join(',')+'&amp;lang='+locale+'&amp;format='+f+'">'+t('导出')+' '+f.toUpperCase()+'</a>').join('') : ''
let timer
export function toast(message){
  clearTimeout(timer)
  $('toast').textContent=message
  $('toast').hidden=false
  timer=setTimeout(()=>$('toast').hidden=true,3600)
}
export function modal(title,html){
  $('modalTitle').textContent=title
  $('modalBody').innerHTML=html
  $('modal').showModal()
}
export const loading=()=>'<div class="empty">'+t('正在读取本地知识库…')+'</div>'
export const failure = err => '<div class="empty"><strong>'+esc(err.message)+'</strong><button data-reload>'+t('重新加载')+'</button></div>'
