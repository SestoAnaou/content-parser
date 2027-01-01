# 三端桌面构建

`desktop/package.json` 的 `version` 是唯一的应用版本来源。Mac 的 CFBundleShortVersionString、Windows 与 Linux 的 Electron 元数据、服务状态、设置页、安装包文件名和 GitHub 发布任务均读取此值。Mac 的 CFBundleVersion 是独立的递增构建号，知识库内部的 schema 版本独立于应用版本。

## 构建准备

在目标系统上克隆仓库并进入项目根目录。建议使用 Python 3.12、curl 和空白虚拟环境。Mac 需 Apple Silicon 和 Command Line Tools，Linux 需 dpkg-deb。Mac 构建脚本从项目目录的 `.venv/bin/python` 启动，先创建并激活该虚拟环境。

```sh
python -m pip install -r requirements.txt -r requirements-youtube.txt pyinstaller==6.22.3 playwright==1.66.1
python -m pytest -q
python scripts/download_model.py
```

桌面发行包需要 `requirements-youtube.txt` 中固定版本的 yt-dlp Python 库。安装包验证会检查引擎能否导入该库，以及分发目录是否包含许可证。无需另装 yt-dlp 可执行文件或 JavaScript 运行时。

## macOS

```sh
./macos/build.sh
./macos/package.sh
./macos/verify.sh
```

输出位于 `dist`。AppKit 窗口使用 WKWebView，图文识别由 Apple Vision 提供。验证脚本只读挂载 DMG 并在隔离的临时知识库中启动应用。

## Windows 和 Linux

```sh
python -m pip install -r desktop/ocr-requirements.txt
python -m pip install --no-deps rapidocr-onnxruntime==1.4.4
python desktop/build.py
```

单独安装 RapidOCR 是为了使用不带 Qt 的 OpenCV。模型随依赖包分发，打包时核对三个模型文件的 SHA-256。识图与转写程序各自加载独立的 ONNX Runtime。运行时不需要自行安装 Python、Node、OpenCV 或另行下载模型。

输出位于 `dist/desktop`。完整解压 ZIP 或安装 DEB 后，可从仓库根目录验证成品。Windows 示例假设将 ZIP 解压到 `C:\Test`。

```powershell
python desktop/check_ocr.py C:\Test\Shiye\resources\ocr\content-ocr.exe
python desktop/check.py C:\Test\Shiye\Shiye.exe
```

```sh
python desktop/check_ocr.py /opt/shiye/resources/ocr/content-ocr
xvfb-run -a python desktop/check.py /opt/shiye/shiye
```

测试使用临时资料目录和自带的中英文图片样张，不访问外部内容平台。图文测试以本地样张模拟网页配图，调用安装包中的识图程序，验证图号、笔记、搜索和 Markdown 输出。音视频测试使用校验过的语音样本和 FFmpeg 生成的画面。

## GitHub Actions

推送到 `desktop/**` 分支会触发三个平台的打包和成品检查。也可从主分支手动运行 **Desktop packages**。只有在主分支手动勾选 `draft` 且三端均通过时，才会创建包含 DMG、ZIP、DEB 和校验文件的 Release 草稿。

发布前检查 README 与发布说明中的版本和下载入口，核对各构建任务的文件哈希与草稿附件一致，再将草稿公开。
