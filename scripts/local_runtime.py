"""Deliberately isolated local llama.cpp backend, no gateway credentials."""

import hashlib
import json
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("RAG_HOME", ROOT / ".local" / "cpu-models")).resolve()
RUNTIME = Path(os.environ.get("LLAMA_SERVER", CACHE / "b13806" / "llama-server.exe"))
WEIGHTS = {
    "e5": [
        "multilingual-e5-small-q8_0.gguf",
        "3a98dd889ee152d923991c60df2fad21e39f7441a5ee302a0a050d5137993b60",
    ],
    "lfm3": [
        "LFM3-1.7B-Q4_K_M.gguf",
        "3793e1e6e2266919d6e015287221b41100175a98eddaba92e111aed3b05c93c4",
    ],
    "qwen": [
        "Qwen3.5-2B-Q4_K_M.gguf",
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ],
    "q06": [
        "../Qwen3-0.6B-Q8_0.gguf",
        "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031",
    ],
    "smol": [
        "../smol-135-q8.gguf",
        "5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83",
    ],
    "q4": [
        "Qwen3.5-4B-Q4_K_M.gguf",
        "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4",
    ],
}


class LocalEngine:
    def __init__(self, key):
        self.key = key
        path, digest = WEIGHTS[key]
        self.path = (CACHE / path).resolve()
        with self.path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise RuntimeError("Unexpected weights")
        self.name = self.path.stem
        self.key_http = secrets.token_hex(24)
        self.client = build_opener(ProxyHandler({}))
        with socket.socket() as test:
            test.bind(("127.0.0.1", 0))
            self.port = test.getsockname()[1]
        self.url = "http://127.0.0.1:" + str(self.port)
        self.process = None

    def request(self, route, body=None, timeout=30):
        headers = {
            "Authorization": "Bearer " + self.key_http,
            "Content-Type": "application/json",
        }
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        with self.client.open(
            Request(self.url + route, data=data, headers=headers), timeout=timeout
        ) as r:
            return json.load(r)

    def chat(self, system, question, max_tokens=22, **options):
        body = {
            "model": self.key,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
            "temperature": 0,
            "seed": 42,
            "max_tokens": max_tokens,
            "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
            **options,
        }
        start = time.perf_counter()
        obj = self.request("/v1/chat/completions", body)
        t = round((time.perf_counter() - start) * 1000)
        return obj["choices"][0]["message"], obj["usage"], t

    def __enter__(self):
        args = [
            str(RUNTIME),
            "-m",
            str(self.path),
            "-a",
            self.key,
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "-c",
            "2048",
            "-np",
            "1",
            "-t",
            "5",
            "-tb",
            "6",
            "-ngl",
            "0",
            "--cache-ram",
            "32",
            "--no-webui",
            "--jinja",
        ]
        if self.key == "e5":
            args += ["--embeddings", "--pooling", "mean", "-b", "2048", "-ub", "2048"]
        else:
            args += ["--reasoning", "off"]
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "TEMP",
                "TMP",
                "LOCALAPPDATA",
                "USERPROFILE",
                "NUMBER_OF_PROCESSORS",
            }
        }
        env["LLAMA_API_KEY"] = self.key_http
        started = time.perf_counter()
        self.process = subprocess.Popen(
            args,
            cwd=RUNTIME.parent,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            while time.perf_counter() - started < 100:
                if self.process.poll() is not None:
                    raise RuntimeError("Server exited: " + str(self.process.returncode))
                try:
                    if self.request("/health", timeout=2).get("status") == "ok":
                        self.load_s = round(time.perf_counter() - started, 2)
                        print(self.key, "ready", self.load_s, flush=True)
                        return self
                except (OSError, HTTPError):
                    pass
                time.sleep(0.2)
            raise TimeoutError("Server not ready")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=10)

    def __exit__(self, *args):
        self.close()


def attach(stack, key):
    server = stack.enter_context(LocalEngine(key))
    os.environ[key.upper() + "_LOCAL_KEY"] = server.key_http
    os.environ[key.upper() + "_LOCAL_PORT"] = str(server.port)
