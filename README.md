# 拾页 · 全平台内容解析工具

把公开分享文案、网页或本地音视频整理成可搜索的笔记。服务只监听本机，默认用本地规则提取笔记，无需账号或 API Key。

## 开始使用

macOS 用户可双击 **启动.command**。如果服务已在运行，它会直接打开浏览器。如果是新启动，请保持终端窗口开启，按 Control+C 停止服务。

也可在项目目录中执行以下命令。首次使用时，请按下方说明单独安装语音模型。

```sh
./start.sh
```

打开 [本机解析台](http://127.0.0.1:8765/) 或 [知识库](http://127.0.0.1:8765/#library)。端口被占用时用 `PORT=8766 ./start.sh`，访问地址中的端口也要相应修改。

1. 粘贴包含完整 http(s) 链接的分享文案，或切到「本地文件」拖入音视频。一次处理第一个链接。按 ⌘/Ctrl+Enter 提交。
2. 等待解析，失败时查看具体阶段和提示。可取消或重试。下载和识别会在分块、分段或当前网络操作结束后响应取消。入库事务开始后不可取消。
3. 点时间戳查看最接近的画面，点图放大。图文的识别结果在每张图对应的折叠区。笔记可编辑、收藏并下载。
4. 在知识库搜索标题、正文、转写、图片文字或笔记。日期按本机收录日期筛选，作者支持部分匹配，标签按完整名称匹配。勾选条目后可批量导出 Markdown 或 JSON，每次最多 250 条。JSON 是条目数组，媒体用本机服务相对路径表示，不内嵌视频或图片。
5. 重复提交优先读取缓存。如源内容改变或补装了模型，勾选「强制重新解析」。刷新会保留收藏、手动编辑的整份笔记和已明确保留的原文件。默认清理下载的音视频与上传临时副本，不影响你选中的本地文件。

## 环境与安装

已验证 macOS arm64、Python 3.12.16、FFmpeg 9.0 和 Node 24.22.3。使用 FastAPI、两线程本地队列、SQLite FTS5 和原生 JavaScript 模块。应用只有解析台、详情和知识库三个视图，静态资源由同一服务提供，免去 Node 构建和第二个进程。FFmpeg 由 imageio-ffmpeg 提供。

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

macOS 有 Command Line Tools 时启动脚本编译 scripts/ocr.swift，使用 Apple Vision 识别图中文字。首次编译和首次识别可能较慢。其他系统仍可使用图片和平台文案。运行 `PARSER_OCR=0 ./start.sh` 可禁用识图。

## 数据和安全

- `data/library.sqlite3` 保存笔记、转写、元数据快照、版本和搜索索引。媒体保存在 `data/media/`。关闭服务后整体备份 data 目录，可通过 PARSER_DATA 改位置。数据库和原文件未加密，请保护本机账户。任务队列仅在内存中，重启后未完成任务需重新提交。
- 按平台和内容 ID 去重，本地文件用 SHA256，短链接保留散列映射。缓存失效或重新解析失败时保留上次成功的记录。任务使用隔离目录，成功写库后才切换媒体路径。解析阶段和耗时可在详情查看。
- 不读取浏览器 Cookie，不自动登录，无互动写入。对需要登录、受限、付费、需 App 或验证的内容停止处理。没有设计 Cookie 导入口。请只使用公开内容和自己有权处理的文件。
- 抓取只允许标准端口 HTTP(S)，逐跳验证 DNS 并固定连接 IP，最多跟随 5 次跳转，拒绝内网与特殊地址。平台媒体限制域名，网页只下载同域前 8 张候选配图，其余地址保存在 JSON。单个请求约限速 12 MiB/s，页面 8 MiB，音视频合计 200 MiB、最长 120 分钟，一组最多 50 张图片。每段视频最多抽取 32 个等间隔代表帧和一张总览图。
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
