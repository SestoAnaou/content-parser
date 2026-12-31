const test = require('node:test')
const assert = require('node:assert/strict')
const {translate, template} = require('./menu.cjs')
const catalog = require('../static/messages.json')

test('Native menus follow the four UI languages and the system preference', () => {
  for (const [language, label] of Object.entries({zh: '文件', en: 'File', ja: 'ファイル', ko: '파일'})) {
    const t = translate(catalog, language, 'en-US')
    const selected = []
    const groups = template(t, id => selected.push(id), () => selected.push('folder'), () => selected.push('releases'))
    assert.equal(groups[0].label, label)
    assert.equal(translate(catalog, 'auto', language + '-XX')('文件'), label)
    const items = groups.flatMap(group => group.submenu)
    const keys = items.map(item => item.accelerator).filter(Boolean)
    assert.equal(keys.length, new Set(keys).size)
    for (const item of items) {
      if (item.type !== 'separator') assert.ok(item.label)
      if (item.click) item.click()
    }
    assert.deepEqual(selected, ['new', 'folder', 'settings', 'home', 'library', 'tasks', 'search', 'help', 'releases'])
  }
  assert.equal(translate(catalog, 'auto', 'de-DE')('文件'), 'File')
})
