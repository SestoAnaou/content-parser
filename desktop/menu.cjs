// The system menu uses the same catalog and language preference as the renderer.
function translate(catalog, preference, system) {
  const selected = preference && preference !== 'auto' ? preference : system
  const code = selected.toLowerCase().split(/[-_]/)[0]
  const language = ['en', 'zh', 'ja', 'ko'].includes(code) ? code : 'en'
  return key => catalog[key]?.[language] ?? key
}

function template(t, action, folder, releases) {
  const command = (key, accelerator, id) => ({
    label: t(key), accelerator, click: () => action(id)
  })
  const role = (key, name, accelerator) => ({label: t(key), role: name, accelerator})
  const separator = {type: 'separator'}
  return [
    {label: t('文件'), submenu: [
      command('新建解析', 'Ctrl+N', 'new'),
      {label: t('打开知识库文件夹'), click: folder},
      separator,
      command('设置…', 'Ctrl+,', 'settings'),
      separator,
      role('关闭窗口', 'close', 'Ctrl+W'),
      role('退出拾页', 'quit', 'Ctrl+Q')
    ]},
    {label: t('编辑'), submenu: [
      role('撤销', 'undo', 'Ctrl+Z'),
      role('重做', 'redo', 'Ctrl+Shift+Z'),
      separator,
      role('剪切', 'cut', 'Ctrl+X'),
      role('复制', 'copy', 'Ctrl+C'),
      role('粘贴', 'paste', 'Ctrl+V'),
      role('全选', 'selectAll', 'Ctrl+A')
    ]},
    {label: t('显示'), submenu: [
      command('工作台', 'Ctrl+1', 'home'),
      command('知识库', 'Ctrl+2', 'library'),
      command('任务中心', 'Ctrl+3', 'tasks'),
      command('搜索知识库', 'Ctrl+K', 'search'),
      separator,
      role('最小化', 'minimize', 'Ctrl+M')
    ]},
    {label: t('帮助'), submenu: [
      command('拾页使用帮助', 'F1', 'help'),
      {label: t('版本与下载'), click: releases},
      role('关于拾页', 'about')
    ]}
  ]
}

module.exports = {translate, template}
