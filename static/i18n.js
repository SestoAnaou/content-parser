// Only app-owned labels enter this catalog. Never traverse a rendered note.
const catalog = await fetch('/static/messages.json').then(r => r.json())
const supported = ['zh','en','ja','ko']
const desktop = window.shiyeDesktop
if (desktop) {
  for (const [key,value] of Object.entries(desktop.prefs)) localStorage.setItem(key,value)
  document.getElementById('version').textContent=desktop.version
  for (const key of document.querySelectorAll('kbd')) key.textContent=key.textContent.replace('⌘','Ctrl')
}
const system = window.shiyeSystemLanguage || desktop?.language || navigator.language
export function resolveLanguage(choice) {
  const code = (choice === 'auto' ? system : choice).toLowerCase().split(/[-_]/)[0]
  return supported.includes(code) ? code : 'en'
}
export let preference = ['auto', ...supported].includes(localStorage.language) ? localStorage.language : 'auto'
export let locale = resolveLanguage(preference)
export function t(key, values = {}) {
  const text = catalog[key]?.[locale] ?? key
  return text.replace(/\{(\w+)\}/g, (original, name) => values[name] ?? original)
}
export function notice(value) {
  const message = String(value || '')
  if (locale === 'zh' || !/[\u3400-\u9fff]/u.test(message)) return message
  if (Object.hasOwn(catalog,message)) return t(message)
  const host=message.match(/^([a-zA-Z0-9.:-]+) /)?.[1]
  const code=message.match(/HTTP \d{3}|\w+Error/)?.[0]
  const reason = [
    [/内网、回环/, '地址已拦截'], [/媒体域名/, '媒体域名受限'],
    [/图片|封面/, '图片下载失败'], [/请求失败|HTTP |超时/, '网络请求失败'],
    [/公开|登录|平台|B站|链接|作品|接口|地址/, '平台限制']
  ].find(([pattern]) => pattern.test(message))?.[1] || '未知错误'
  return [host,code,t(reason)].filter(Boolean).join(' · ')
}
export const stageName = stage => t(({identify:'识别',fetch:'抓取',download:'下载',transcribe:'转写 / 识图',frames:'抽帧',summarize:'总结',save:'入库'})[stage] || '处理')
export const jobLabel = j => ({
  running: t('正在{stage}', {stage:stageName(j.stage)}),
  queued: t('排队中'),done:t(j.cached?'缓存命中':'已完成'),
  failed:t('{stage}失败',{stage:stageName(j.stage)}),cancelled:t('任务已取消')
})[j.status]
export const formatDate = date => {
  const value = new Date(date)
  return Number.isNaN(+value) ? date : value.toLocaleString(locale, {dateStyle:'medium', timeStyle:'short'})
}

// Bind the initial document before any dynamic data is inserted. This keeps
// inputs, selections and pending jobs intact when the preference changes.
const labels=[]
const walker=document.createTreeWalker(document,NodeFilter.SHOW_TEXT)
while(walker.nextNode()){
  const node=walker.currentNode, key=node.data.trim()
  if(Object.hasOwn(catalog,key))labels.push(()=>{node.data=t(key)})
}
for(const attr of ['aria-label','placeholder','title']){
  for(const el of document.querySelectorAll('['+attr+']')){
    const key=el.getAttribute(attr)
    if(Object.hasOwn(catalog,key))labels.push(()=>el.setAttribute(attr,t(key)))
  }
}
export function setLanguage(choice){
  preference=choice
  locale=resolveLanguage(choice)
  document.documentElement.lang=locale==='zh'?'zh-Hans':locale
  for(const update of labels)update()
  document.getElementById('language').value=preference
}
setLanguage(preference)
