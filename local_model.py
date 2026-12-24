"""Run a free language model on this computer, for `python serve.py --local`.

It needs Ollama (https://ollama.com). The model runs on the processor and is read from disk, because
a graphics card would reserve 4 to 5 GB of ordinary memory for it on Windows. Here it is about 3 GB.
Everything is stored in this project's folder, under .cache/ollama.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / ".cache" / "ollama"
SCRATCH = ROOT / ".cache" / "tmp"
HOST = "127.0.0.1:11435"  # not Ollama's usual port, so a server that already runs stays untouched
BASE = "qwen3.5:4b"
NAME = "qwen3.5-4b-text"
NEEDED_GB = 5  # the model takes about 3, the rest is for everything else on the computer
SETTINGS = {
    "OLLAMA_MODELS": str(MODELS), "OLLAMA_HOST": HOST, "OLLAMA_NUM_PARALLEL": "1",
    "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_FLASH_ATTENTION": "1",
    "OLLAMA_KV_CACHE_TYPE": "q8_0",
    # Without these two, old prompts stay in memory and it grows by up to 8 GB.
    "LLAMA_ARG_CACHE_RAM": "0", "LLAMA_ARG_CTX_CHECKPOINTS": "4",
    "TMP": str(SCRATCH), "TEMP": str(SCRATCH),
}  # fmt: skip


def free_gb() -> float | None:
    """Memory that Windows can still promise. If it runs out, other programs fail too."""
    if sys.platform != "win32":
        return None

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong)
            for name in ("ram", "ram_free", "commit", "commit_free", "virtual", "virtual_free", "x")
        ]

    status = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.commit_free / 2**30


def check_memory(free: float | None) -> None:
    if free is not None and free < NEEDED_GB:
        raise SystemExit(
            f"Only {free:.1f} GB of memory is free, and the model needs {NEEDED_GB} to start "
            "safely. Close other programs, such as games or browsers, and try again."
        )


def call(path: str, body: dict | None = None, timeout: float = 5) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(  # noqa: S310
        f"http://{HOST}{path}", data, {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as reply:  # noqa: S310
        return json.loads(reply.read() or b"{}")


def running() -> bool:
    try:
        call("/api/version", timeout=1)
    except (urllib.error.URLError, TimeoutError):
        return False
    return True


def modelfile(shown: str) -> str:
    """The text part of the model only. Pictures are not needed and cost another 0.6 GB."""
    lines = shown.split("LICENSE")[0].splitlines()
    parts = [line[5:].strip().strip('"') for line in lines if line.startswith("FROM ")]
    text = max(parts, key=lambda path: Path(path).stat().st_size)
    kept = [line for line in lines if line.startswith(("TEMPLATE ", "RENDERER ", "PARSER "))]
    settings = ["num_gpu 0", "use_mmap true", f"num_thread {min(10, os.cpu_count() or 4)}"]
    return "\n".join([f'FROM "{text}"', *kept, *(f"PARAMETER {s}" for s in settings)]) + "\n"


def start() -> tuple[subprocess.Popen | None, dict[str, str]]:
    """Start the server if needed, fetch the model once, and return what the app must know."""
    program = shutil.which("ollama")
    if program is None:
        raise SystemExit("Install Ollama first: https://ollama.com")
    if not running():
        check_memory(free_gb())
    MODELS.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    env, server = os.environ | SETTINGS, None
    if not running():
        server = subprocess.Popen(  # noqa: S603
            [program, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        for _ in range(60):
            if running():
                break
            time.sleep(0.5)
        else:
            server.terminate()
            raise SystemExit("Ollama did not start")
    names = {model["name"].split(":latest")[0] for model in call("/api/tags")["models"]}
    if NAME not in names:
        if BASE not in names:
            print(f"Downloading {BASE} once, 3.3 GB, to {MODELS}")
            subprocess.run([program, "pull", BASE], env=env, check=True)  # noqa: S603
        shown = subprocess.run(  # noqa: S603
            [program, "show", "--modelfile", BASE],
            env=env, check=True, capture_output=True, encoding="utf-8",
        ).stdout  # fmt: skip
        recipe = SCRATCH / "Modelfile"
        recipe.write_text(modelfile(shown), encoding="utf-8")
        subprocess.run([program, "create", NAME, "-f", str(recipe)], env=env, check=True)  # noqa: S603
    return server, {"P2P_MODEL": f"ollama:{NAME}", "OLLAMA_HOST": HOST}
