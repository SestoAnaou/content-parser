import AppKit
import WebKit

final class Desktop: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, WKScriptMessageHandler {
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1160, height: 790),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
    let engine = Process(), input = Pipe(), output = Pipe()
    let smoke = CommandLine.arguments.contains("--smoke-test")
    var web: WKWebView!
    var address: URL?
    var root: URL!
    var closing = false
    var loaded = false
    let languages = ["zh","en","ja","ko"]
    var language = "zh"
    var systemLanguage: String {
        let code = (Locale.preferredLanguages.first ?? "en").prefix(2).lowercased()
        return languages.contains(code) ? code : "en"
    }
    lazy var messages: [String:[String:String]] = {
        guard let url = Bundle.main.resourceURL?.appendingPathComponent("engine/_internal/static/messages.json"),
              let data = try? Data(contentsOf:url) else { return [:] }
        return (try? JSONDecoder().decode([String:[String:String]].self, from:data)) ?? [:]
    }()
    func tr(_ key:String) -> String { messages[key]?[language] ?? key }
    func selectLanguage(_ preference:String) {
        language = languages.contains(preference) ? preference : systemLanguage
        window.title = tr("拾页")
        menus()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let preference = smoke ? "auto" : UserDefaults.standard.string(forKey:"language") ?? "auto"
        selectLanguage(preference)
        let fm = FileManager.default
        root = smoke ? fm.temporaryDirectory.appendingPathComponent("ShiyeCheck-" + UUID().uuidString)
            : fm.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("拾页")
        do { try fm.createDirectory(at: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700]) }
        catch { fail("无法创建本地知识库，请检查用户文件夹权限。"); return }
        window.minSize = NSSize(width: 880,height: 620)
        window.isReleasedWhenClosed = false
        window.center()
        if !smoke { window.setFrameAutosaveName("ShiyeMain") }
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        let controller = configuration.userContentController
        controller.add(self, name: "desktop")
        var prefs = ["language":preference]
        for key in ["layout","theme","keep","originsCollapsed"] { prefs[key] = UserDefaults.standard.string(forKey:key) }
        let json = String(data: try! JSONEncoder().encode(prefs), encoding:.utf8)!
        let script = "window.shiyeSystemLanguage='\(systemLanguage)';window.addEventListener('error',e=>window.failureMsg=String(e.message||e.target.src||e.target.href)+' '+e.lineno,true);for(const [k,v] of Object.entries(\(json))) if(localStorage.getItem(k)===null)localStorage.setItem(k,v)"
        controller.addUserScript(WKUserScript(source:script,injectionTime:.atDocumentStart,forMainFrameOnly:true))
        web = WKWebView(frame: .zero,configuration:configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        window.contentView = web
        let spinner = NSProgressIndicator()
        spinner.style = .spinning
        spinner.translatesAutoresizingMaskIntoConstraints = false
        web.addSubview(spinner)
        NSLayoutConstraint.activate([spinner.centerXAnchor.constraint(equalTo:web.centerXAnchor),spinner.centerYAnchor.constraint(equalTo:web.centerYAnchor)])
        spinner.startAnimation(nil)
        if smoke { window.orderBack(nil) } else {
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        }
        engine.executableURL = Bundle.main.resourceURL!.appendingPathComponent("engine/ShiyeEngine")
        engine.environment = ["PATH":"/usr/bin:/bin:/usr/sbin:/sbin","HOME":fm.homeDirectoryForCurrentUser.path,
                              "PARSER_DATA":root.path,"LANG":"en_US.UTF-8","TMPDIR":fm.temporaryDirectory.path]
        engine.currentDirectoryURL = root
        engine.standardInput = input
        engine.standardOutput = output
        engine.terminationHandler = { [weak self] _ in DispatchQueue.main.async {
            if let self, !self.closing { self.fail("解析服务已停止，请退出后重新打开拾页。") }
        }}
        do { try engine.run() } catch { fail("解析服务启动失败，请重新安装完整的拾页应用。"); return }
        DispatchQueue.global().async { [self] in
            let line = String(data:output.fileHandleForReading.availableData,encoding:.utf8) ?? ""
            let fields = line.split(whereSeparator: { $0.isWhitespace })
            guard fields.count == 2, let port = Int(fields[0]) else { return }
            DispatchQueue.main.async {
                let url = URL(string:"http://127.0.0.1:\(port)/")!
                self.address = url
                var request = URLRequest(url:url)
                request.setValue(String(fields[1]),forHTTPHeaderField:"X-Shiye-Session")
                self.web.load(request)
            }
        }
        DispatchQueue.main.asyncAfter(deadline:.now()+45) { [self] in
            if !loaded && !closing { fail("启动超时，请确认应用完整并重试。") }
        }
    }

    func fail(_ text:String) {
        if closing { return }
        closing = true
        if smoke { fputs(text+"\n",stderr); exit(1) }
        let alert = NSAlert()
        alert.messageText = tr(text)
        alert.runModal()
        NSApp.terminate(nil)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) {
        closing = true
        try? input.fileHandleForWriting.close()
    }
    func menus() {
        let bar = NSMenu()
        func group(_ name:String) -> NSMenu {
            let m = NSMenu(title:tr(name))
            bar.addItem(withTitle:tr(name),action:nil,keyEquivalent:"").submenu=m
            return m
        }
        func action(_ m:NSMenu,_ title:String,_ selector:Selector,_ key:String) {
            let item = m.addItem(withTitle:tr(title),action:selector,keyEquivalent:key)
            item.target=self
        }
        let app = group("拾页")
        app.addItem(withTitle:tr("关于拾页"),action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        action(app,"设置…",#selector(settings),",")
        app.addItem(.separator())
        app.addItem(withTitle:tr("隐藏拾页"),action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:tr("退出拾页"),action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let file = group("文件")
        action(file,"新建解析",#selector(home),"n")
        action(file,"打开知识库文件夹",#selector(folder),"")
        file.addItem(withTitle:tr("关闭窗口"),action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        let edit = group("编辑")
        for (title,selector,key) in [("撤销","undo:","z"),("重做","redo:","Z"),("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {
            edit.addItem(withTitle:tr(title),action:NSSelectorFromString(selector),keyEquivalent:key)
        }
        let view = group("显示")
        action(view,"搜索知识库",#selector(search),"k")
        action(view,"任务中心",#selector(tasks),"3")
        view.addItem(withTitle:tr("最小化"),action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        let help = group("帮助")
        action(help,"拾页使用帮助",#selector(helpPage),"?")
        action(help,"版本与下载",#selector(releases),"")
        NSApp.mainMenu=bar
    }
    @objc func home(){ web.evaluateJavaScript("location.hash='home';document.querySelector('[data-source=text]').click();setTimeout(()=>document.getElementById('text').focus(),100);void 0") }
    @objc func search(){ web.evaluateJavaScript("location.hash='library';setTimeout(()=>document.querySelector('[name=q]').focus(),100);void 0") }
    @objc func tasks(){ web.evaluateJavaScript("location.hash='tasks'") }
    @objc func settings(){ web.evaluateJavaScript("location.hash='settings'") }
    @objc func helpPage(){ web.evaluateJavaScript("document.getElementById('help').click()") }
    @objc func folder(){ NSWorkspace.shared.open(root) }
    @objc func releases(){ NSWorkspace.shared.open(URL(string:"https://github.com/SestoAnaou/content-parser/releases")!) }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, local(message.frameInfo.request.url),let command = message.body as? String else {return}
        if command == "folder" {folder()}
        if command == "releases" {releases()}
        if command == "licenses" { NSWorkspace.shared.open(Bundle.main.resourceURL!.appendingPathComponent("Licenses")) }
        if command == "paste",let text=NSPasteboard.general.string(forType:.string) {
            web.callAsyncJavaScript("const t=document.getElementById('text'); t.value=value;t.dispatchEvent(new Event('input'));t.focus()",arguments:["value":String(text.prefix(12000))],in:nil,in:.page,completionHandler:nil)
        }
        let pair=command.components(separatedBy:"=")
        if pair.count == 2, pair[0] == "language", (languages + ["auto"]).contains(pair[1]) {
            if !smoke {UserDefaults.standard.set(pair[1], forKey:"language")}
            selectLanguage(pair[1])
        }
        if !smoke, pair.count==2, ["theme","keep","layout","originsCollapsed"].contains(pair[0]), ["light","dark","grid","list","true","false"].contains(pair[1]) {
            UserDefaults.standard.set(pair[1],forKey:pair[0])
        }
    }
    func local(_ url:URL?) -> Bool {
        guard let url,let address else {return false}
        return url.host == address.host && url.port == address.port && url.scheme == "http"
    }
    func webView(_ webView:WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler:@escaping(WKNavigationActionPolicy)->Void) {
        let url=action.request.url
        if local(url) {
            decisionHandler(action.shouldPerformDownload || url?.path=="/api/export" ? .download : .allow)
        } else {
            if action.navigationType == .linkActivated,let url, ["https","http"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
            decisionHandler(.cancel)
        }
    }
    func webView(_ webView:WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate=self }
    func download(_ download:WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename:String,completionHandler:@escaping(URL?)->Void) {
        guard local(response.url) else {completionHandler(nil);return}
        if smoke { completionHandler(root.appendingPathComponent("check.md"));return }
        let panel=NSSavePanel()
        panel.nameFieldStringValue=(suggestedFilename as NSString).lastPathComponent
        panel.beginSheetModal(for:window){ result in completionHandler(result == .OK ? panel.url:nil) }
    }
    func download(_ download:WKDownload,didFailWithError error:Error,resumeData:Data?) {
        if (error as NSError).code != NSURLErrorCancelled { NSAlert(error:error).beginSheetModal(for:window) }
    }
    func webView(_ webView:WKWebView, runOpenPanelWith parameters:WKOpenPanelParameters, initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping([URL]?)->Void) {
        let panel=NSOpenPanel()
        panel.canChooseDirectories=false
        panel.allowsMultipleSelection=false
        panel.beginSheetModal(for:window){ result in completionHandler(result == .OK ? panel.urls:nil) }
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loaded=true
        webView.subviews.filter{$0 is NSProgressIndicator}.forEach{$0.removeFromSuperview()}
        guard smoke else {return}
        web.callAsyncJavaScript("""
        await new Promise(r=>setTimeout(r,700))
        const s=await (await fetch('/api/status')).json()
        if(document.querySelector('#home').hidden) {
          const script=await fetch('/static/app.js')
          throw Error('load '+script.status+' '+window.failureMsg+' '+document.querySelectorAll('svg').length+' '+document.body.innerText.slice(0,100))
        }
        if (!s.asr || !s.ocr || !s.desktop || !document.querySelector('#composer') || document.querySelector('#home').hidden) throw Error('desktop '+JSON.stringify(s)+' '+document.body.innerText.slice(0,160)+' '+document.querySelectorAll('script').length)
        for (const name of ['library','tasks','settings','home']){
          location.hash=name
          await new Promise(r=>setTimeout(r,260))
          if (!document.getElementById(name) || document.getElementById(name).hidden) throw Error(name)
        }
        location.hash='settings'
        await new Promise(r=>setTimeout(r,250))
        for(const code of ['en','ja','zh','auto','ko']){
          const select=document.getElementById('language')
          select.value=code
          select.dispatchEvent(new Event('change'))
          await new Promise(r=>setTimeout(r,100))
          if(code!=='auto' && !document.documentElement.lang.startsWith(code)) throw Error('Language switch failed: '+code)
        }
        location.hash='home'
        await new Promise(r=>setTimeout(r,250))
        const wav=new ArrayBuffer(32044),v=new DataView(wav)
        for (const [off,tag] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']])for(let k=0;k<tag.length;k++)v.setUint8(off+k,tag.charCodeAt(k))
        for(const [off,n] of [[4,32036],[16,16],[24,16000],[28,32000],[40,32000]])v.setUint32(off,n,true)
        for(const [off,n] of [[20,1],[22,1],[32,2],[34,16]])v.setUint16(off,n,true)
        const transfer=new DataTransfer()
        transfer.items.add(new File([wav],'check.wav',{type:'audio/wav'}))
        const field=document.getElementById('file')
        field.files=transfer.files
        field.dispatchEvent(new Event('change'))
        document.getElementById('submit').click()
        for(let n=0;n<70&&!document.querySelector('#detail #edit');n++)await new Promise(r=>setTimeout(r,150))
        if(!document.querySelector('#detail #edit'))throw Error('upload '+document.body.innerText.slice(0,420))
        document.querySelector('#detail a[download]').click()
        await new Promise(r=>setTimeout(r,1000))
        location.hash='home'
        document.querySelector('[data-source=text]').click()
        await new Promise(r=>setTimeout(r,500))
        return 'WKWebView, navigation and file upload OK'

        """,arguments:[:],in:nil,in:.page){ [self] result in
            switch result {
            case .success(let value):
                print(value)
                guard let data=try? String(contentsOf:root.appendingPathComponent("check.md"),encoding:.utf8), data.contains("## 전사"), language == "ko", NSApp.mainMenu?.item(at:1)?.submenu?.title == "파일" else {
                    fail("Localized export or menu check failed: " + language + " / " + (NSApp.mainMenu?.item(at:1)?.submenu?.title ?? "-")); return
                }
                print("Native Markdown export OK")
                web.takeSnapshot(with:nil){ image,_ in
                    if let data=image?.tiffRepresentation, let png=NSBitmapImageRep(data:data)?.representation(using:.png,properties:[:]){
                        try? png.write(to:self.root.appendingPathComponent("screen.png"))
                        print(self.root.path)
                    }
                    NSApp.terminate(nil)
                }
            case .failure(let e): fail(String(describing:e))
            }
        }
    }
}
let app=NSApplication.shared
let delegate=Desktop()
app.setActivationPolicy(.regular)
app.delegate=delegate
app.run()
