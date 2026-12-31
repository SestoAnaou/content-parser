"""Private, short-lived loopback service owned by a desktop window."""

import os
import secrets
import socket
import sys
import threading
from pathlib import Path

import uvicorn


def main():
    os.umask(0o077)
    resources = Path(sys.executable).resolve().parents[1]
    os.environ["PARSER_MODELS"] = str(resources / "models")
    helper = "content-ocr.exe" if sys.platform == "win32" else "content-ocr"
    directory = resources if sys.platform == "darwin" else resources / "ocr"
    os.environ["PARSER_OCR_BIN"] = str(directory / helper)
    os.environ["PARSER_SESSION"] = secrets.token_urlsafe(32)
    from parserapp.main import app, queue

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            loop="asyncio",
            http="h11",
            ws="none",
            access_log=False,
            log_level="error",
            proxy_headers=False,
        )
    )

    async def ready():
        print(sock.getsockname()[1], os.environ["PARSER_SESSION"], flush=True)

    app.router.on_startup.append(ready)

    def monitor_window():
        # A closed pipe also covers the window process crashing.
        sys.stdin.buffer.read(1)
        with queue.lock:
            for job in queue.jobs.values():
                job.stop.set()
        server.should_exit = True

    threading.Thread(target=monitor_window, daemon=True).start()
    server.run(sockets=[sock])


if __name__ == "__main__":
    main()
