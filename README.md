# 拾页 · 全平台内容解析工具

把公开分享文案、网页或本地音视频整理成可搜索的笔记。服务只监听本机，默认用本地规则提取笔记，无需账号或 API Key。

## 拾页 v0.5.1 桌面版

[下载三端安装包与 SHA-256 校验文件](https://github.com/SestoAnaou/content-parser/releases/tag/v0.5.1)　|　[更新与安装说明](desktop/RELEASE.md)　|　[本机构建](desktop/BUILD.md)

| 系统 | 下载 | 安装 |
| --- | --- | --- |
| macOS 13+ · Apple Silicon | [DMG](https://github.com/SestoAnaou/content-parser/releases/download/v0.5.1/Shiye-0.5.1-macOS-arm64.dmg) | 将「拾页」拖进「应用程序」。 |
| Windows 10 / 11 x64 | [ZIP](https://github.com/SestoAnaou/content-parser/releases/download/v0.5.1/Shiye-0.5.1-Windows-x64.zip) | 完整解压后运行 Shiye 文件夹中的 Shiye.exe。 |
| Ubuntu 24.04 x64 | [DEB](https://github.com/SestoAnaou/content-parser/releases/download/v0.5.1/Shiye-0.5.1-Linux-amd64.deb) | 在下载目录执行 `sudo apt install ./Shiye-0.5.1-Linux-amd64.deb`，然后从应用菜单启动。 |

三端内置 Python 运行环境、FFmpeg 和 SenseVoiceSmall。解析图文链接时，Mac 使用 Apple Vision，Windows 和 Linux 使用内置 RapidOCR 在本机识别图片中的中英文。识别结果按图号展示，可搜索并随笔记导出。旧版已收录的链接可勾选「强制重新解析」更新。

Windows 版未做发布者签名，Mac 版未使用 Apple Developer ID 签名或公证。请从本项目下载并核对校验值。Linux 需要图形桌面和 glibc 2.39 或更高版本。

使用 Ctrl+N 新建解析、Ctrl+K 搜索、Ctrl+3 打开任务、Ctrl+, 打开设置。Mac 使用 ⌘ 代替 Ctrl。任务中心仅显示本次会话。关闭最后一个窗口会退出应用。应用按次分配回环端口，只接受当前应用会话的请求。外部网页在系统浏览器中打开。

### 知识库位置

| 系统 | 默认目录 |
| --- | --- |
| macOS | `~/Library/Application Support/拾页` |
| Windows | `%APPDATA%\Shiye\Library` |
| Linux | `~/.config/Shiye/Library` |

实际位置以「设置 → 知识库位置」为准。升级前先退出并备份整个目录。桌面版与源码版独立存储。仅在桌面版尚无笔记时，将源码版 data 中的 library.sqlite3 和 media 一起复制到桌面版数据目录。不要覆盖已有笔记。

## 笔记回看

在笔记里点击可用的时间戳，可以定位到保留的原片或最接近的关键帧。笔记和导出文件中的时间标记保持原样。侧栏的「内容来源」可以折叠，应用会记住上次的选择。

## 界面语言

在「设置 → 使用偏好 → 语言」中选择跟随系统、简体中文、English、日本語或 한국어。默认读取操作系统或浏览器的首选语言。中文地区统一使用简体中文，其他未支持的语言回退为英语。切换后应用立即更新，并在本机记住选择。Mac 版可用 ⌘, 打开设置。

界面、应用自带菜单、常用提示、日期和 Markdown 导出标题随选择变化。系统提供的文件对话框可能仍使用系统语言。原始标题、正文、字幕、转写、已有笔记和 JSON 字段保持原样。设置不会将内容发送给翻译服务，也不更改语音识别模型或总结语言。

词表保存在 `static/messages.json`。运行 `.venv/bin/python scripts/check_languages.py` 可在临时知识库中验证语言切换、刷新记忆和窄屏布局，需安装 Playwright 和 Google Chrome。

## 启动源码版

macOS 用户可双击 **启动.command**。如果服务已在运行，它会直接打开浏览器。如果是新启动，请保持终端窗口开启，按 Control+C 停止服务。

也可在项目目录中执行以下命令。首次使用时，请按下方说明单独安装语音模型。

```sh
./start.sh
```

打开 [本机解析台](http://127.0.0.1:8765/) 或 [知识库](http://127.0.0.1:8765/#library)。端口被占用时用 `PORT=8766 ./start.sh`，访问地址中的端口也要相应修改。

1. 粘贴包含完整 http(s) 链接的分享文案，或切到「本地文件」拖入音视频。一般分享文案提取首个链接。批量时直接粘贴每行一个完整链接，最多 20 行。按 ⌘/Ctrl+Enter 提交。
2. 等待解析，失败时查看具体阶段和提示。可取消或重试。下载和识别会在分块、分段或当前网络操作结束后响应取消。入库事务开始后不可取消。
3. 点时间戳查看最接近的画面，点图放大。图文的识别结果在每张图对应的折叠区。笔记可编辑、收藏并下载。
4. 在知识库搜索标题、正文、转写、图片文字或笔记。日期按本机收录日期筛选，作者支持部分匹配，标签按完整名称匹配。勾选条目后可批量导出 Markdown 或 JSON，每次最多 250 条。JSON 是条目数组，媒体用本机服务相对路径表示，不内嵌视频或图片。
5. 重复提交优先读取缓存。如源内容改变或补装了模型，勾选「强制重新解析」。刷新会保留收藏、手动编辑的整份笔记和已明确保留的原文件。默认清理下载的音视频与上传临时副本，不影响你选中的本地文件。

## 环境与安装

已验证 macOS arm64、Python 3.12.16、FFmpeg 9.0 和 Node 24.22.3。使用 FastAPI、两线程本地队列、SQLite FTS5 和原生 JavaScript 模块。工作台、详情、知识库、收藏、任务中心和设置共用同一前端，静态资源由同一服务提供，免去 Node 构建和第二个进程。FFmpeg 由 imageio-ffmpeg 提供。

克隆仓库后进入项目目录。仓库不包含虚拟环境、语音模型和本地知识库。需要 uv 或 Python 3.11+（推荐 3.12，SQLite 需支持 FTS5 trigram）、curl 和 POSIX shell。首次运行启动脚本会安装 requirements.txt 中的依赖，之后在依赖未变化时可离线启动。下载模型是单独的显式步骤。

```sh
# 在项目目录下任选一种安装 SenseVoiceSmall 的方式
.venv/bin/python scripts/download_model.py
# GitHub 发布资源不可达时，本机采用下列镜像并逐文件校验 SHA256
.venv/bin/python scripts/download_model.py --mirror
# 已有官方压缩包时
.venv/bin/python scripts/download_model.py --archive /path/to/model.tar.bz2
```

模型位于 `models/sensevoice/`，本机约 241 MiB。优先用平台字幕，缺少字幕时抽取单声道 16 kHz 音频，依照静音位置分段识别。未安装模型时会提示，并保留可用画面和元数据。可选英文回退依赖用 `uv pip install faster-whisper` 安装，再执行 `.venv/bin/python scripts/download_model.py --whisper`。仅在 SenseVoice 不存在或未识别出文本时使用。替换已加载的模型后重启服务。

macOS 有 Command Line Tools 时启动脚本编译 scripts/ocr.swift，使用 Apple Vision 识别图中文字。首次编译和首次识别可能较慢。Windows 和 Linux 发行包会自动配置独立的识图程序。源码版可通过 `PARSER_OCR_BIN` 指定已构建的识图程序路径。运行 `PARSER_OCR=0 ./start.sh` 可禁用识图。

## 代理、fake-IP 与访问提示

使用 TUN 代理时不需要设置环境变量。提交链接后打开「设置」，查看本次启动的 **TUN · fake-IP** 状态。「已命中」表示至少有一次连接使用了虚拟地址，「尚未命中」也可能是代理返回了真实公网地址。

- 只有域名的全部 DNS 结果都属于 `198.18.0.0/15` 时，拾页才按域名建立 TUN 连接，并在实际连接时再次检查全部结果。公网地址继续固定连接，HTTPS 仍按原始域名校验证书。
- 直接输入虚拟 IP、混合公网与虚拟地址、解析出内网或其他保留地址都会被拒绝。每次重定向都会重新检查目标，媒体来源仍受域名白名单限制。
- macOS 上，如果 YouTube 或 X 的相关域名返回公网 IP，且系统已为该域名启用本机 HTTP 代理转发 HTTPS，拾页会通过该代理连接已核验的公网 IP。「设置」会另行显示「系统代理」。只支持无凭据的回环地址，遵循系统排除列表。此路径不用于模型接口，也不会修改系统设置。

| 任务提示 | 含义与处理 |
| --- | --- |
| 网络层 | DNS、连接、TLS 或代理出错，或地址被安全策略拦截。先检查网络及代理规则。 |
| 平台风控层 | 平台要求人机验证、登录，或限制访问频率。请稍后再试，拾页不会代为验证。 |
| 内容不可用层 | 链接可能失效，内容可能被删除、设为私密、限区，或没有可用的公开媒体。可换用有效公开链接或有权处理的本地文件。 |

上述提示适用于 YouTube、X 和小红书。三端安装包均含 [yt-dlp 的 Python 库](https://github.com/yt-dlp/yt-dlp)，仅用于提取 YouTube 公开信息。源码版可用 `uv pip install -r requirements-youtube.txt` 安装，未安装时仍可读取公开播放页。拾页先尝试人工字幕，再尝试自动字幕。无可用字幕时，优先选择体积最小的公开音轨交给本地 SenseVoice 转写，并使用低分辨率视频提取关键帧。只有字幕或音频时无法生成关键帧。

不读取浏览器 Cookie，不执行远程播放器脚本，不获取额外验证令牌，也不绕过付费、地区、年龄或账号要求。平台可能限制同一网络出口的匿名请求，公开链接仍可能无法解析。

## 数据和安全

- `data/library.sqlite3` 保存笔记、转写、元数据快照、版本和搜索索引。媒体保存在 `data/media/`。关闭服务后整体备份 data 目录，可通过 PARSER_DATA 改位置。数据库和原文件未加密，请保护本机账户。任务队列仅在内存中，重启后未完成任务需重新提交。
- 按平台和内容 ID 去重，本地文件用 SHA256，短链接保留散列映射。缓存失效或重新解析失败时保留上次成功的记录。任务使用隔离目录，成功写库后才切换媒体路径。解析阶段和耗时可在详情查看。
- 不读取浏览器 Cookie，不自动登录，无互动写入。对需要登录、受限、付费、需 App 或验证的内容停止处理。没有设计 Cookie 导入口。请只使用公开内容和自己有权处理的文件。
- 抓取只允许标准端口 HTTP(S)，逐跳验证 DNS，公网连接固定 IP，最多跟随 5 次跳转。仅上文所述的 TUN 虚拟地址可走例外路径。平台媒体限制域名，网页只下载同域前 8 张候选配图，其余地址保存在 JSON。单个请求约限速 12 MiB/s，页面 8 MiB，音视频合计 200 MiB、最长 120 分钟，一组最多 50 张图片。每段视频最多抽取 32 个等间隔代表帧和一张总览图。
- FFmpeg 通过参数数组执行，禁用网络和播放列表格式。网页脚本不会执行，提取的文本经转义展示。服务限定本机同源，关闭访问日志。请勿通过公网转发端口或把本服务作为多人账户系统使用。
- 可选的兼容模型总结仅在启动前同时设置 OPENAI_API_KEY、OPENAI_MODEL 后生效。OPENAI_BASE_URL 默认为 https://api.openai.com/v1 ，可指定其他公网 HTTPS 服务根路径（通常含 /v1）。密钥只通过本机环境注入，不要写进代码、分享链接或提交记录。**启用后标题、正文、识图文字及转写节选会发送到所配置的服务**，最多 32000 字符。接口须支持 Chat Completions 和 JSON 输出，禁用重定向。校验失败自动回退本地规则。

## 代码和验证

- parserapp/adapters 下各平台独立实现 fetch，注册与识别逻辑在该包的 __init__.py。统一返回元数据、正文、字幕、章节和媒体来源。net.py 是受限网络层。
- jobs.py 处理任务状态、取消、去重、版本缓存与清理。media.py 和 ocr.py 处理语音、画面与图片。notes.py 提供规则提取、模型调用和 Markdown 导出。library.py 负责事务与索引，main.py 提供本地 API，static 存放界面。
- 长度至少 3 个字符时走 FTS5 trigram 短语匹配，短词在索引内容上做子串查找。规则版按线索选择原句，营销与待核查标注仅用于提醒，不能判断真伪。转写、OCR 和人名、品牌、数字都可能有误，应对照原文、帧或原图确认。

```sh
# 离线回归，不需要远程平台或模型
.venv/bin/python -m pytest -q
# 另开终端，保持本机服务运行。此命令将重新抓取样例、入库、复查缓存
.venv/bin/python scripts/acceptance.py
# 或选择样例和有权处理的本地文件，模型包内有示例时可运行
.venv/bin/python scripts/acceptance.py douyin-video douyin-note bilibili web models/sensevoice/zh.wav
# 可选浏览器回归，需要 Google Chrome，使用样例库且恰有两条抖音记录
uv pip install playwright
.venv/bin/python scripts/browser_check.py
```

验收脚本遇到外部平台不可用时会报告失败并返回非零退出码。浏览器脚本使用临时浏览器会话，将页面截图保存到 data 目录。详见 [本机验收记录](验收记录.md)。


## 从源码构建 Apple Silicon 版

需要 macOS、Apple Silicon、Xcode Command Line Tools、uv 和约 3 GB 可用空间。在项目根目录执行以下命令。第三方许可和来源见 [组件说明](macos/notices/来源说明.txt)。发行版包含 FunAudioLLM / 阿里巴巴集团的 SenseVoiceSmall，采用 sherpa-onnx 的 int8 转换。

```sh
uv venv --python 3.12
uv pip install -r requirements.txt -r requirements-youtube.txt pyinstaller==6.22.3
.venv/bin/python scripts/download_model.py --mirror
.venv/bin/python -m pytest -q
./macos/build.sh
./macos/package.sh
./macos/verify.sh
```

构建使用 Swift AppKit、WKWebView 和 PyInstaller。只生成本地 ad-hoc 完整性签名，不使用开发者证书。DMG 和 SHA256SUMS.txt 在 dist 目录下。verify.sh 从只读镜像检查原生窗口、临时知识库、上传和导出、打包后的 ASR、抽帧及缓存。另加 `--online` 可测试两条公开抖音链接。模型目录内需要中文测试样本 zh.wav，该样本不进入安装包。
