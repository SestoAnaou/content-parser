#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
export PATH="$HOME/.local/bin:$PATH"
if ! test -x .venv/bin/python || ! cmp -s requirements.txt .venv/.installed; then
  if command -v uv >/dev/null; then
    test -x .venv/bin/python || uv venv --python 3.12
    uv pip install -r requirements.txt
  else
    python3 -c 'import sys; assert sys.version_info >= (3,11), "请先安装 uv 或 Python 3.11+"'
    test -x .venv/bin/python || python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
  fi
  cp requirements.txt .venv/.installed
fi
if [ "$(uname)" = Darwin ] && [ "${PARSER_OCR:-1}" != 0 ] && xcode-select -p >/dev/null 2>&1 && [ scripts/ocr.swift -nt .venv/bin/content-ocr ]; then
  swiftc -module-cache-path "$PWD/.venv/swift-cache" scripts/ocr.swift -o .venv/bin/content-ocr || echo "Apple Vision 不可用，将跳过识图"
fi
exec .venv/bin/python -m uvicorn parserapp.main:app --host 127.0.0.1 --port "${PORT:-8765}" --no-access-log
