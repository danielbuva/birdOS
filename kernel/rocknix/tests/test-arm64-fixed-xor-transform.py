#!/usr/bin/env python3
"""Real upstream XOR selection and correctness regression coverage."""
from pathlib import Path
import hashlib
import importlib.util
import subprocess
import tempfile
import sys
ROOT = Path(__file__).resolve().parents[3]
TESTS = ROOT / "kernel/rocknix/tests"
FIXTURES = TESTS / "fixtures/fixed-xor"
TRANSFORM = ROOT / "kernel/rocknix/transform-arm64-fixed-xor.py"
spec = importlib.util.spec_from_file_location("fixed_xor", TRANSFORM)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
original = (FIXTURES / "arm64-xor.h").read_bytes()
assert hashlib.sha256(original).hexdigest() == m.SOURCE_SHA256
result = m.transform(original)
assert result == original + m.SUFFIX
assert result.count(b"#define XOR_SELECT_TEMPLATE(x) (&xor_block_32regs)") == 1
for bad in (b"", original + b" ", result):
    try:
        m.transform(bad)
    except SystemExit:
        pass
    else:
        raise AssertionError("source drift or repeated transform accepted")
with tempfile.TemporaryDirectory(prefix="bird-fixed-xor-") as temp:
    root = Path(temp)
    source = root / "xor.h"
    source.write_bytes(original)
    subprocess.run([sys.executable, str(TRANSFORM), str(source)], check=True)
    assert source.read_bytes() == result
    assert subprocess.run([sys.executable, str(TRANSFORM), str(source)], capture_output=True).returncode != 0
    assert source.read_bytes() == result
    link = root / "link.h"
    link.symlink_to(source)
    assert subprocess.run([sys.executable, str(TRANSFORM), str(link)], capture_output=True).returncode != 0
    binary = root / "xor-test"
    subprocess.run(["clang", "-O2", "-g", "-fsanitize=address,undefined", "-I", str(FIXTURES), str(TESTS / "fixed-xor-correctness.c"), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print("ARM64 fixed XOR source and arithmetic tests: PASS")
