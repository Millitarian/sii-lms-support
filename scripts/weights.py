"""Fetch the portable model from an immutable revision. Never bundle it in git."""

import hashlib
import shutil
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/09816acd5d99df7be770d85ea30822623dab342c/SmolLM2-135M-Instruct-Q8_0.gguf"
SHA = "5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83"


def download(dest):
    dest = Path(dest)
    tmp = dest.with_suffix(".partial")
    for attempt in range(3):
        try:
            path = URL + ("?download=true", "", "?download=1")[attempt]
            with (
                urlopen(
                    Request(
                        path,
                        headers={
                            "User-Agent": "sii-support/1.0",
                            "Accept-Encoding": "identity",
                        },
                    ),
                    timeout=100,
                ) as src,
                tmp.open("wb") as out,
            ):
                shutil.copyfileobj(src, out)
            with tmp.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
                    print("Incomplete model download", tmp.stat().st_size, flush=True)
                    raise OSError("Unexpected checksum")
            tmp.replace(dest)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


if __name__ == "__main__":
    download(sys.argv[1])
