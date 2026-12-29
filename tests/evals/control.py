"""Negative control on a copy, never modify the measured report."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from quality_gate import violations
from score import read

if __name__ == "__main__":
    original = Path(sys.argv[1])
    if violations(original):
        raise SystemExit("Positive control failed")
    corrupted = read(original)
    incident = next(row for row in corrupted["rows"] if row["id"] == "03")
    incident["priority"] = "normal"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "negative.json"
        path.write_text(json.dumps(corrupted), "utf8")
        check = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("quality_gate.py")),
                str(path),
            ],
            capture_output=True,
            encoding="utf8",
        )
        print(check.returncode, check.stderr.strip())
        if (
            check.returncode != 1
            or "BLOCK" not in check.stderr
            or "escalation" not in check.stderr
        ):
            raise SystemExit("Expected gate to reject a lost incident")
