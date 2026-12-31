## 拾页 0.5.0 · Mac 桌面版

适用于 Apple Silicon（arm64），构建目标 macOS 13 及以上。在 macOS 27.3 的 Apple Silicon Mac 实测。Intel Mac 暂不支持。Windows 和 Linux 需下载对应的 ZIP 或 DEB。

**安装**　下载下方的 `Shiye-0.5.0-macOS-arm64.dmg`，打开后将「拾页」拖入 Applications，再从应用程序中启动。无需安装 Python、FFmpeg 或额外模型。源代码压缩包不是安装包。

**首次打开**　此版未使用 Apple Developer ID 签名，未经 Apple 公证。macOS 可能拦截网上下载的应用。请先核对下载来源和 SHA-256，确认信任后按 [Apple 官方说明](https://support.apple.com/zh-cn/102445) 操作，不必关闭系统安全保护。

### 本次更新

Mac 版与 Windows、Linux 使用统一版本号。保留 Apple Vision 离线图片识别和原生菜单。三端安装方式、兼容范围和更新内容见[完整发布说明](../desktop/RELEASE.md)。

升级时先退出旧版，再将新版拖入原来的应用程序目录并替换旧版。知识库单独存放，无需重新导入。

### 功能

- 独立窗口、系统菜单、拖放文件、深浅色偏好和原生导出。使用 ⌘N 新建解析、⌘K 搜索和 ⌘, 打开设置。
- 每行一个链接，一次最多 20 条。任务中心展示进度和错误，可取消和重试。
- 内置 SenseVoiceSmall、FFmpeg 及 Apple Vision 识图功能。本地音视频可离线处理，公开链接仍需联网。
- 可搜索的知识库、按平台筛选、收藏、编辑笔记和批量导出。保留原件后可播放 WebKit 支持的音视频并按转写定位。

### 数据与限制

数据保存在用户目录的 `Library/Application Support/拾页`，与源码版的 data 目录独立。安装包不含个人知识库。关闭最后一个窗口会结束会话，未完成任务需重新提交。桌面版默认使用本地规则总结。

仅访问公开内容。平台登录要求、地区限制、网络条件和接口变动可能导致解析失败。YouTube、X 和小红书此前在测试网络中未完成真实解析。

另已验证四语切换、浏览器偏好记忆、只读镜像启动、原生菜单、文件上传、韩文 Markdown 导出、本地音视频转写、抽帧和缓存。下载后可使用同页的 SHA256SUMS.txt 校验安装包。
