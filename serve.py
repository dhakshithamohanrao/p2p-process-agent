"""Start the service and the pages together, and stop both if one of them ends."""

from __future__ import annotations

import os
import subprocess
import sys
import time

import httpx

from api.app import PORT


def main() -> int:
    port = os.environ.get("PORT", "8501")
    host = os.environ.get("P2P_HOST", "127.0.0.1")
    service = subprocess.Popen([sys.executable, "-m", "api.app"])  # noqa: S603
    pages = None
    try:
        for _ in range(120):
            if service.poll() is not None:
                return service.returncode or 1
            try:
                httpx.get(f"http://127.0.0.1:{PORT}/status", timeout=2)
                break
            except httpx.TransportError:
                time.sleep(0.5)
        pages = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "streamlit", "run", "streamlit_app.py", "--server.port", port,
             "--server.address", host, "--server.headless", "true"]
        )  # fmt: skip
        while service.poll() is None and pages.poll() is None:
            time.sleep(1)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for process in (pages, service):
            if process and process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    sys.exit(main())
