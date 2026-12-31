#!/bin/sh
set -eu
cd "$(dirname "$0")"
url="http://127.0.0.1:${PORT:-8765}"
ready() {
    curl --noproxy '*' --max-time 1 -fsS "$url/api/status" 2>/dev/null | grep -q '"asr"'
}
if ready; then
    open "$url"
    exit 0
fi
(
    for i in $(seq 1 240); do
        if ready; then open "$url"; exit; fi
        sleep 1
    done
) &
exec ./start.sh
