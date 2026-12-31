#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/python -m PyInstaller --noconfirm --clean --onedir --name ShiyeEngine \
 --paths . --specpath build --workpath build/freeze --distpath build/runtime \
 --collect-submodules parserapp.adapters --collect-binaries sherpa_onnx \
 --hidden-import=uvicorn.protocols.http.h11_impl --hidden-import=uvicorn.loops.asyncio \
 --exclude-module=playwright --exclude-module=pytest --exclude-module=faster_whisper \
 --exclude-module=tkinter --exclude-module=IPython --exclude-module=matplotlib \
 parserapp/desktop_engine.py
