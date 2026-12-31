const {app, BrowserWindow, dialog, ipcMain, Menu, screen, shell} = require('electron')
const {spawn} = require('node:child_process')
const {createInterface} = require('node:readline')
const fs = require('node:fs')
const path = require('node:path')

const {translate, template} = require('./menu.cjs')
const resources = process.resourcesPath
const catalog = JSON.parse(fs.readFileSync(path.join(resources, 'engine/_internal/static/messages.json'), 'utf8'))
const t = key => translate(catalog, prefs.language, app.getLocale())(key)

const data = path.join(app.getPath('userData'), 'Library')
const settings = path.join(data, 'preferences.json')
const allowed = new Map([
  ['language', ['auto', 'zh', 'en', 'ja', 'ko']],
  ['theme', ['light', 'dark']],
  ['layout', ['list', 'grid']],
  ['keep', ['true', 'false']],
  ['originsCollapsed', ['true', 'false']]
])
const prefs = {}
let win, engine, closing = false

function openFolder(folder) {
  shell.openPath(folder).then(err => { if (err) dialog.showErrorBox(t('拾页'), err) })
}

function updateMenu() {
  const send = action => win?.webContents.send('shiye:action', action)
  const releases = () => shell.openExternal('https://github.com/SestoAnaou/content-parser/releases')
  app.setAboutPanelOptions({
    applicationName: t('拾页'), applicationVersion: app.getVersion(),
    iconPath: path.join(__dirname, 'shiye.png')
  })
  Menu.setApplicationMenu(Menu.buildFromTemplate(template(t, send, () => openFolder(data), releases)))
}

function persist() {
  try {
    fs.writeFileSync(settings + '.tmp', JSON.stringify(prefs), {mode: 0o600})
    fs.renameSync(settings + '.tmp', settings)
  } catch (err) { dialog.showErrorBox(t('拾页'), err.message) }
}

function initialBounds(bounds) {
  const fallback = {width: 1160, height: 820}
  if (!bounds || !['x','y','width','height'].every(k => Number.isSafeInteger(bounds[k]))) return fallback
  const {x, y, width, height} = bounds
  // A second monitor may have been unplugged since the previous session.
  const area = screen.getDisplayNearestPoint({x, y}).workArea
  const w = Math.max(880, Math.min(width, area.width))
  const h = Math.max(620, Math.min(height, area.height))
  return {
    width: w, height: h,
    x: Math.max(area.x, Math.min(x, area.x + area.width - w)),
    y: Math.max(area.y, Math.min(y, area.y + area.height - h))
  }
}

function fatal(error) {
  if (closing) return
  console.error(error)
  dialog.showErrorBox(t('拾页'), t('解析服务启动失败，请重新安装完整的拾页应用。') + '\n' + data)
  app.quit()
}

function startEngine() {
  return new Promise((resolve, reject) => {
    const bin = process.platform === 'win32' ? 'ShiyeEngine.exe' : 'ShiyeEngine'
    engine = spawn(path.join(resources, 'engine', bin), [], {
      cwd: data, windowsHide: true, stdio: ['pipe', 'pipe', 'inherit'],
      env: {...process.env, PARSER_DATA: data, PYTHONUTF8: '1'}
    })
    const timer = setTimeout(() => reject(new Error('Engine timed out')), 60000)
    engine.once('error', reject)
    engine.once('exit', code => {
      clearTimeout(timer)
      if (!closing) fatal(new Error('Engine exited: ' + code))
    })
    const lines = createInterface({input: engine.stdout})
    lines.once('line', line => {
      clearTimeout(timer)
      const match = /^(\d{1,5}) ([A-Za-z0-9_-]{43})$/.exec(line)
      if (!match) return reject(new Error('Invalid engine handshake'))
      resolve({origin: 'http://127.0.0.1:' + match[1], ticket: match[2]})
    })
  })
}

function registerCommands(origin) {
  const trusted = event => win && event.sender === win.webContents &&
    event.senderFrame === win.webContents.mainFrame && event.senderFrame.url.startsWith(origin + '/')
  ipcMain.on('shiye:initial', event => {
    event.returnValue = trusted(event) ? {prefs: Object.fromEntries([...allowed.keys()].filter(k => k in prefs).map(k => [k, prefs[k]])), data, language: app.getLocale(), version: app.getVersion()} : {}
  })
  ipcMain.on('shiye:command', (event, command) => {
    if (!trusted(event) || typeof command !== 'string') return
    if (command === 'paste') return win.webContents.paste()
    if (command === 'folder' || command === 'licenses') {
      const folder = command === 'folder' ? data : path.join(resources, 'Licenses')
      openFolder(folder)
      return
    }
    const [key, value] = command.split('=')
    if (!allowed.get(key)?.includes(value)) return
    prefs[key] = value
    persist()
    if (key === 'language') updateMenu()
  })
}

async function start() {
  fs.mkdirSync(data, {recursive: true, mode: 0o700})
  try {
    const saved = JSON.parse(fs.readFileSync(settings, 'utf8'))
    prefs.bounds = saved.bounds
    prefs.maximized = saved.maximized === true
    for (const [k, choices] of allowed) if (choices.includes(saved[k])) prefs[k] = saved[k]
  } catch (error) {
    if (error.code !== 'ENOENT') console.warn('Could not read preferences')
  }
  updateMenu()
  const {origin, ticket} = await startEngine()
  if (closing) return
  registerCommands(origin)
  win = new BrowserWindow({
    ...initialBounds(prefs.bounds), minWidth: 880, minHeight: 620, show: false,
    title: 'Shiye', icon: path.join(__dirname, 'shiye.png'),
    backgroundColor: prefs.theme === 'dark' ? '#202022' : '#ffffff',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      sandbox: true, nodeIntegration: false, contextIsolation: true,
      partition: 'shiye', spellcheck: false
    }
  })
  const contents = win.webContents, session = contents.session
  // Do not let OS proxy settings forward the loopback session.
  await session.setProxy({mode: 'direct'})
  session.webRequest.onBeforeSendHeaders((details, done) => {
    if (!details.url.startsWith(origin + '/')) return done({cancel: true})
    details.requestHeaders['X-Shiye-Session'] = ticket
    done({requestHeaders: details.requestHeaders})
  })
  session.setPermissionRequestHandler((_wc, _permission, respond) => respond(false))
  session.setPermissionCheckHandler(() => false)
  contents.on('will-navigate', event => event.preventDefault())
  contents.setWindowOpenHandler(({url}) => {
    const target = URL.parse(url)
    if (target && ['http:', 'https:'].includes(target.protocol) && target.origin !== origin &&
        !target.username && !target.password) shell.openExternal(target.href).catch(console.error)
    return {action: 'deny'}
  })
  session.on('will-download', (event, item) => {
    const url = new URL(item.getURL())
    if (url.origin !== origin || !(url.pathname === '/api/export' || url.pathname.startsWith('/media/'))) {
      event.preventDefault()
      return
    }
    item.setSaveDialogOptions({title: t('另存为'), defaultPath: path.basename(item.getFilename())})
    item.once('done', (_event, state) => {
      if (state === 'interrupted' && !closing) dialog.showErrorBox(t('拾页'), t('保存失败，请检查磁盘空间和文件夹权限。'))
    })
  })
  // Closing a renderer directly may bypass BrowserWindow's close event.
  // Capture normal bounds on every change, coalescing writes during a drag.
  let pending
  function recordBounds() {
    if (!win || win.isDestroyed() || win.isMinimized()) return
    prefs.bounds = win.getNormalBounds()
    prefs.maximized = win.isMaximized()
  }
  function flushBounds() {
    clearTimeout(pending)
    recordBounds()
    persist()
  }
  for (const event of ['move', 'resize', 'maximize', 'unmaximize']) {
    win.on(event, () => {
      recordBounds()
      clearTimeout(pending)
      pending = setTimeout(persist, 300)
    })
  }
  win.once('ready-to-show', () => {
    if (!win) return
    if (prefs.maximized) win.maximize()
    win.show()
    flushBounds()
  })
  win.on('close', flushBounds)
  win.on('closed', () => {
    clearTimeout(pending)
    win = null
    persist()
  })
  await win.loadURL(origin + '/')
}

if (!app.requestSingleInstanceLock()) app.quit()
else {
  app.on('second-instance', () => {
    if (win?.isMinimized()) win.restore()
    win?.show()
    win?.focus()
  })
  app.on('window-all-closed', () => app.quit())
  app.on('before-quit', () => {
    closing = true
    engine?.stdin.end()
  })
  app.whenReady().then(start).catch(fatal)
}
