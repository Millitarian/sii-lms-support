import hashlib
import shutil
import sys
import time
import urllib.request
import zipfile
from urllib.error import HTTPError, URLError

from local_runtime import CACHE

models = {
    "e5": [
        "janusz-bit/multilingual-e5-small-gguf",
        "57c0a8f1481a66ca991375e4f87311c9e4bd0cc5",
        "multilingual-e5-small-q8_0.gguf",
        132440544,
        "3a98dd889ee152d923991c60df2fad21e39f7441a5ee302a0a050d5137993b60",
    ],
    "lfm3": [
        "LiquidAI/LFM3-1.7B-GGUF",
        "cd0c74c575b5c416f3011b5b4c298077f26ca8c2",
        "LFM3-1.7B-Q4_K_M.gguf",
        1099627808,
        "3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4",
    ],
    "qwen": [
        "unsloth/Qwen3.5-2B-GGUF",
        "f6d5376be1edb4d416d56da11e5397a961aca8ae",
        "Qwen3.5-2B-Q4_K_M.gguf",
        1280835840,
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ],
    "q4": [
        "unsloth/Qwen3.5-4B-GGUF",
        "e87f176479d0855a907a41277aca2f8ee7a09523",
        "Qwen3.5-4B-Q4_K_M.gguf",
        2740937888,
        "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4",
    ],
}


root = CACHE
root.mkdir(parents=True, exist_ok=True)


def get(url, name, size, digest):
    path = root / name
    partial = path.with_suffix(path.suffix + ".part")
    if not path.is_file():
        if shutil.disk_usage(root).free < size + 3 * 1024**3:
            raise OSError("insufficient free disk")
        for i in range(5):
            offset = partial.stat().st_size if partial.exists() else 0
            if offset == size:
                break
            print(name, "start", offset, flush=True)
            headers = {"User-Agent": "sii-local-support/1"}
            if offset:
                headers["Range"] = "bytes=" + str(offset) + "-"
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(url, headers=headers), timeout=65
                ) as r:
                    if r.status == 206 and not r.headers.get(
                        "Content-Range", ""
                    ).startswith("bytes " + str(offset) + "-"):
                        raise ValueError("bad part")
                    with partial.open(
                        "ab" if offset and r.status == 206 else "wb"
                    ) as out:
                        shutil.copyfileobj(r, out, 1024 * 1024)
                if partial.stat().st_size == size:
                    break
            except (HTTPError, URLError, TimeoutError, ConnectionError) as e:
                print(name, type(e).__name__, getattr(e, "code", None), flush=True)
                time.sleep(i + 2)
        if partial.stat().st_size != size:
            raise ValueError("incomplete file")
    target = path if path.exists() else partial
    with target.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != digest:
        raise ValueError("bad weights checksum")
    if target != path:
        target.replace(path)
    print("verified", path.name, path.stat().st_size, flush=True)
    return path


def download(key):
    repo, revision, name, size, digest = models[key]
    return get(
        "https://huggingface.co/"
        + repo
        + "/resolve/"
        + revision
        + "/"
        + name
        + "?download=true",
        name,
        size,
        digest,
    )


def runtime():
    tag = "b13806"
    dest = root / tag
    if (dest / "llama-server.exe").exists():
        return
    name = "llama-b13806-bin-win-cpu-x64.zip"
    url = "https://github.com/ggml-org/llama.cpp/releases/download/" + tag + "/" + name
    z = get(
        url,
        name,
        27823113,
        "baa4d5c83fb4b662f4e43669a765e1bae1710135e3878d05269ef86d77e086fd",
    )
    with zipfile.ZipFile(z) as ar:
        for k in ar.namelist():
            if not (dest / k).resolve().is_relative_to(dest):
                raise ValueError("archive error")
        ar.extractall(dest)


if __name__ == "__main__":
    runtime()
    for model in sys.argv[1:] or ["qwen", "e5"]:
        download(model)
