"""Fetch a pinned asset with bounded, resumable HTTP range requests."""

import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


MODEL_ID = "tencent/Hy-MT3-1.8B-GGUF"
MODEL_REV = "02969629feae5b30a9c084179517a5de188f8862"
MODEL_NAME = "Hy-MT3-1.8B-Q4_K_M.gguf"
MODEL_SIZE = 1348432160
MODEL_SHA = "bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942"
MODEL_URL = f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REV}/{MODEL_NAME}"
MODEL_MIRROR = f"https://www.modelscope.cn/models/Tencent-Hunyuan/Hy-MT3-1.8B-GGUF/resolve/master/{MODEL_NAME}"


def fetch(url, destination, size, sha256=None, notify=lambda completed, total: None, chunk_size=8 << 20, mirror=None):
    destination = Path(destination)
    if destination.is_file() and destination.stat().st_size == size:
        if not sha256 or digest(destination) == sha256:
            return destination
    staging = destination.with_suffix(destination.suffix + ".parts")
    staging.mkdir(parents=True, exist_ok=True)
    ranges = [(offset, min(size, offset + chunk_size)) for offset in range(0, size, chunk_size)]

    def download(part):
        offset, stop = part
        target = staging / str(offset)
        if target.is_file() and target.stat().st_size == stop - offset:
            return target
        pending = target.with_suffix(".pending")
        for attempt in range(4):
            try:
                endpoint = mirror if mirror and (offset // chunk_size + attempt) % 2 else url
                request = Request(endpoint + ("&" if "?" in endpoint else "?") +
                                  urlencode({"download": "true", "part": offset}),
                                  headers={"Range": f"bytes={offset}-{stop - 1}"})
                with urlopen(request, timeout=30) as response, pending.open("wb") as stream:
                    if response.status != 206 or response.headers.get("Content-Range") != f"bytes {offset}-{stop - 1}/{size}":
                        raise IOError("Unexpected response for asset range")
                    remaining = stop - offset
                    while remaining:
                        chunk = response.read(min(1 << 20, remaining))
                        if not chunk:
                            raise IOError("Incomplete model download")
                        stream.write(chunk)
                        remaining -= len(chunk)
                pending.replace(target)
                return target
            except OSError:
                if attempt >= 3:
                    raise
                time.sleep(0.5 * (attempt + 1))

    total = 0
    with ThreadPoolExecutor(max_workers=min(10, len(ranges))) as pool:
        for future in as_completed(pool.submit(download, part) for part in ranges):
            total += future.result().stat().st_size
            notify(total, size)
    pending = destination.with_suffix(destination.suffix + ".assembling")
    with pending.open("wb") as stream:
        for offset, stop in ranges:
            part = staging / str(offset)
            with part.open("rb") as source:
                while chunk := source.read(1 << 20):
                    stream.write(chunk)
    if sha256 and digest(pending) != sha256:
        pending.unlink()
        for offset, _ in ranges:
            (staging / str(offset)).unlink(missing_ok=True)
        raise IOError("The downloaded model checksum does not match")
    os.replace(pending, destination)
    for offset, _ in ranges:
        (staging / str(offset)).unlink(missing_ok=True)
    with suppress(OSError):
        staging.rmdir()
    return destination


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / MODEL_NAME
    fetch(MODEL_MIRROR, target, MODEL_SIZE, MODEL_SHA,
          lambda completed, total: print(f"{100 * completed / total:.0f}%", flush=True), mirror=MODEL_URL)
