拾页首次提供 Windows 和 Linux 桌面版。两个包都内置解析引擎、FFmpeg 和 SenseVoiceSmall，无需安装 Python、配置 API Key 或另外下载语音模型。

### 下载与安装

| 系统 | 下载文件 | 使用方式 |
| --- | --- | --- |
| Windows 10 / 11 x64 | `Shiye-0.4.0-Windows-x64.zip` | 将整个 ZIP 解压到本机，进入 Shiye 文件夹并运行 Shiye.exe。请保留同目录下的依赖文件。 |
| Ubuntu 24.04 x64 | `Shiye-0.4.0-Linux-amd64.deb` | 在下载目录运行下方安装命令，然后从应用菜单打开「拾页」。 |
| macOS · Apple Silicon | [下载 Mac 版 v0.3.1](https://github.com/SestoAnaou/content-parser/releases/tag/v0.3.1) | Mac 版沿用上一版 DMG。 |

```sh
sudo apt install ./Shiye-0.4.0-Linux-amd64.deb
```

安装包未做 Windows 发布者签名。下载后可对照同页的 `SHA256SUMS.txt` 核对文件。Linux 需要图形桌面、glibc 2.39 或更高版本以及包声明的依赖。其他 Debian 系发行版未做实机验证。当前不提供 ARM 版 Windows 或 Linux 安装包。

### 可以做什么

- 粘贴公开链接或分享文案，或拖入本地音视频。每批最多 20 个链接，单个文件上限 200 MiB。
- 优先使用可用字幕，缺少字幕时可对获取到的音频在本机转写。点击笔记里的时间戳，查看附近的关键帧或定位原片。
- 搜索和收藏笔记，编辑后导出 Markdown 或 JSON。支持简体中文、英语、日语、韩语与深浅色模式。
- 使用 Ctrl+N 新建解析，Ctrl+K 搜索，Ctrl+Enter 提交，Ctrl+3 查看任务，Ctrl+, 打开设置。

### 存储与限制

从「设置 → 知识库位置」打开数据文件夹。资料保存在本机，关闭窗口会结束当前会话，未完成的任务需重新提交。迁移前请退出应用并备份整个知识库。

Windows 和 Linux 首版保留图片和平台文案，暂不提供图片文字识别。原片能否直接播放取决于编码格式。链接解析仍受平台登录、地域和访问限制影响。请仅处理有权使用的内容。
