"""Download the BPI Challenge 2019 log and check it. The data itself is never committed.

Source: https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853 (CC BY 4.0)
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = (
    "https://data.4tu.nl/file/35ed7122-966a-484e-a0e1-749b64e3366d/"
    "864493d1-3a58-47f6-ad6f-27f95f995828"
)
MD5 = "4eb909242351193a61e1c15b9c3cc814"
SIZE = 728_558_522
TARGET = Path(__file__).parent / "raw" / "BPI_Challenge_2019.xes"
CHUNK = 1 << 20
SEGMENT = 16 << 20
CONNECTIONS = 4  # polite to a university server


def md5_of(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        while block := handle.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def is_valid(path: Path, size: int = SIZE, md5: str = MD5) -> bool:
    """Size first, because it is instant; the checksum decides."""
    return path.exists() and path.stat().st_size == size and md5_of(path) == md5


def _segments(size: int, segment: int = SEGMENT) -> list[tuple[int, int]]:
    """Inclusive byte ranges that cover the file exactly once."""
    return [(start, min(start + segment, size) - 1) for start in range(0, size, segment)]


def _fetch(start: int, end: int, folder: Path, attempts: int = 6) -> Path:
    """Fetch one byte range. A finished range is kept, so a second run continues."""
    path = folder / f"{start:010d}"
    want = end - start + 1
    if path.exists() and path.stat().st_size == want:
        return path
    headers = {"User-Agent": "python-urllib", "Range": f"bytes={start}-{end}"}
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(URL, headers=headers)
            with urllib.request.urlopen(request, timeout=30) as response:
                if response.status != 206:
                    raise OSError(f"server ignored the byte range ({response.status})")
                with path.open("wb") as out:
                    shutil.copyfileobj(response, out, CHUNK)
            if path.stat().st_size == want:
                return path
        except OSError as error:
            print(f"range {start:,}: {error}, attempt {attempt}", flush=True)
        time.sleep(min(2**attempt, 20))
    raise RuntimeError(f"could not download bytes {start:,} to {end:,}")


def download(target: Path = TARGET) -> Path:
    if is_valid(target):
        print(f"already downloaded and checked: {target}")
        return target
    folder = target.parent / "segments"
    folder.mkdir(parents=True, exist_ok=True)
    ranges = _segments(SIZE)
    paths = []
    with ThreadPoolExecutor(CONNECTIONS) as pool:
        for path in pool.map(lambda r: _fetch(*r, folder), ranges):
            paths.append(path)
            if len(paths) % 10 == 0 or len(paths) == len(ranges):
                print(f"{len(paths)} of {len(ranges)} segments", flush=True)
    part = target.with_suffix(".part")
    with part.open("wb") as out:
        for path in paths:
            with path.open("rb") as handle:
                shutil.copyfileobj(handle, out, CHUNK)
    shutil.rmtree(folder)
    if not is_valid(part):
        part.unlink()
        raise RuntimeError("the downloaded file failed the size or MD5 check")
    part.replace(target)
    print(f"downloaded and checked: {target}")
    return target


if __name__ == "__main__":
    try:
        download()
    except RuntimeError as error:
        sys.exit(str(error))
