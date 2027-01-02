#!/usr/bin/env python3
"""External ordinary completed-write conformance, no simulated cuts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

WRITER = Path(__file__).resolve().parent / "conformance/saves/writer.py"
CHECKER = WRITER.with_name("checker.py")
STYLES = ("in-place", "rename", "mapped", "delayed-flush")


def expected(start):
    # Independently derive the repeating byte sequence by modular addition,
    # without importing the writer, and expand the 256-byte period.
    row = bytearray()
    value = start
    for _ in range(256):
        row.append(value)
        value = (value + 17) & 255
    return bytes(row) * 64


def check(path, expected_bytes):
    observed = path.read_bytes()
    if observed != expected_bytes:
        raise AssertionError("fictional data differs from independent expectation")
    return hashlib.sha256(observed).hexdigest()


def main():
    baseline, changed = expected(11), expected(84)
    count = 0
    with tempfile.TemporaryDirectory(prefix="fictional-save-conformance-") as tmp:
        for style in STYLES:
            folder = Path(tmp) / style
            folder.mkdir()
            target = folder / "fictional.sav"
            target.write_bytes(baseline)
            sibling = folder / "preferences.txt"
            sibling.write_text("original fictional settings\n", encoding="utf-8")
            for generation, bytes_expected in ((0, baseline), (1, changed), (1, changed), (0, baseline)):
                result = subprocess.run([sys.executable, str(WRITER), str(folder), style,
                                         str(generation)], check=True, capture_output=True,
                                        text=True, timeout=15)
                assert result.stdout.strip() == f"complete {style} generation={generation} bytes=16384"
                digest = check(target, bytes_expected)
                recognition = subprocess.run([sys.executable, "-B", str(CHECKER), str(target)],
                                             check=True, capture_output=True, text=True,
                                             timeout=15)
                assert json.loads(recognition.stdout) == {
                    "generation": generation, "length_matches": True, "sha256": digest
                }
                assert sibling.read_text(encoding="utf-8") == "original fictional settings\n"
                assert {p.name for p in folder.iterdir()} == {"fictional.sav", "preferences.txt"}
                print(f"{style} generation {generation}: {digest}")
                count += 1
    print(f"PASS {count} ordinary completed writes, reopened by independent reader")


if __name__ == "__main__":
    main()
