// The renderer receives plain preference values and a narrow command channel.
// No Node objects, file APIs, clipboard contents or engine credentials cross it.
const {contextBridge, ipcRenderer} = require('electron')
if (process.isMainFrame && location.protocol === 'http:' && location.hostname === '127.0.0.1') {
  contextBridge.exposeInMainWorld('shiyeDesktop', {
    ...ipcRenderer.sendSync('shiye:initial'),
    onAction: callback => {
      ipcRenderer.on('shiye:action', (_event, id) => callback(id))
    },
    send: command => ipcRenderer.send('shiye:command', command)
  })
}
