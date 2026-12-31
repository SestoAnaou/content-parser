# Windows 和 Linux 打包

两个平台使用同一套前端和解析引擎。桌面窗口由 Electron 提供，解析引擎由 PyInstaller 按目标平台打包。程序只监听本机的随机端口，每次启动都会建立独立会话。远程文章和平台链接交给系统浏览器打开。

## 在本机构建

在 Windows x64 或 Ubuntu 24.04 x64 上克隆仓库，进入项目根目录。建议使用干净的 Python 3.12 虚拟环境，并确认系统有 curl。Linux 还需要 dpkg-deb。各平台分别构建，不支持在 Mac 上交叉打包。

```sh
python -m pip install -r requirements.txt pyinstaller==6.22.3 playwright==1.66.1
python -m pytest -q
python scripts/download_model.py
python desktop/build.py
```

脚本从官方发布页获取指定版本的 Electron 和语音模型，并在使用前验证 SHA-256。输出位于 `dist/desktop`。安装目录下的 `resources/Licenses` 收录第三方组件说明。运行时无需系统 Python、Node 或独立的模型下载步骤。

## 验证发行包

先完整解压 Windows ZIP 或安装 Linux DEB，再在仓库根目录运行。以下命令使用临时用户目录，不会读取日常使用的知识库。Linux 无桌面会话时需要 xvfb 和 xauth。

```powershell
python desktop/check.py C:\Test\Shiye\Shiye.exe
```

```sh
xvfb-run -a python desktop/check.py /opt/shiye/shiye
```

检查程序启动两次，测试会话隔离、界面语言、设置、链接识别、本地视频上传、离线转写、抽帧、导出、重启与缓存。测试使用从校验过的模型包取得的语音样本，配合 FFmpeg 生成测试画面。它不访问外部内容平台。

## GitHub Actions

推送到 `desktop/**` 分支会触发两个平台的构建和成品测试。也可以在主分支手动运行 **Desktop packages**。只有在主分支手动勾选 `draft` 且两个平台均通过时，才会创建带安装包和校验文件的 Release 草稿。公开发布需另行操作。

发布前检查 `desktop/package.json` 中的版本、`desktop/RELEASE.md` 中的文件名、下载入口、架构与已知限制。Mac 仍使用 `macos/build.sh` 和 `macos/package.sh` 独立构建。
