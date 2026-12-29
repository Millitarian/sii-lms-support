"""Boot the pinned official Linux distribution on tmpfs, without a second OS image."""

import hashlib
import os
import secrets
import tarfile
import time
from pathlib import Path
from urllib.request import urlopen

URL = "https://dl.grafana.com/grafana/release/12.3.2/grafana_12.3.2_21390657659_linux_amd64.tar.gz"
SHA256 = "f8675fc07f43f38268bb9132bf4014a26a4f4956f93a697047046ba9268f9d9b"


def main():
    root = Path("/tmp/gf")
    root.mkdir(exist_ok=True)
    file = Path("/tmp/grafana.tgz")
    if Path("/opt/grafana.tgz").is_file():
        file = Path("/opt/grafana.tgz")
    else:
        for i in range(3):
            try:
                with urlopen(URL, timeout=60) as response, file.open("wb") as target:
                    while data := response.read(1024 * 1024):
                        target.write(data)
                break
            except OSError:
                if i == 2:
                    raise
                time.sleep(2)
    with file.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != SHA256:
            raise RuntimeError("Grafana archive hash mismatch")
    with tarfile.open(file, "r:gz") as archive:
        archive.extractall(root, filter="data")
    binary = next(root.glob("*/bin/grafana"))
    os.chdir(binary.parents[1])
    os.environ.update(
        GF_SECURITY_ADMIN_PASSWORD=secrets.token_urlsafe(36),
        GF_SECURITY_SECRET_KEY=secrets.token_urlsafe(36),
        OBS_PASSWORD=Path("/run/observe/key").read_text().strip(),
    )
    os.execv(binary, [str(binary), "server"])


if __name__ == "__main__":
    main()
