#!/usr/bin/env python3
"""Real upstream XOR selection and correctness regression coverage."""
from pathlib import Path
import hashlib
import importlib.util
import os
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
    # A clean control distinguishes a sandboxed leak checker from a
    # failure in the regression binary. Keep ASan and UBSan active.
    flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"]
    subprocess.run(["clang", "-O2", "-g", *flags, "-I", str(FIXTURES),
                    str(TESTS / "fixed-xor-correctness.c"), "-o", binary], check=True)
    control = root / "sanitizer-control"
    subprocess.run(["clang", *flags, "-x", "c", "-", "-o", control],
                   input="int main(void) { return 0; }\n", text=True, check=True)
    probe = subprocess.run([control], capture_output=True, text=True)
    env = os.environ.copy()
    if probe.returncode:
        if (probe.returncode == 1
                and "LeakSanitizer has encountered a fatal error" in probe.stderr
                and "LeakSanitizer does not work under ptrace" in probe.stderr
                and "ERROR: AddressSanitizer" not in probe.stderr
                and "runtime error:" not in probe.stderr):
            env["ASAN_OPTIONS"] = (env.get("ASAN_OPTIONS", "") + ":detect_leaks=0").lstrip(":")
        else:
            sys.stderr.write(probe.stderr)
            probe.check_returncode()
    subprocess.run([str(binary)], env=env, check=True)
    if probe.returncode:
        print("ARM64 fixed XOR source and arithmetic tests (ASan/UBSan): PASS")
        print("SKIP: LeakSanitizer control cannot inspect processes on this host")
        sys.exit(77)
print("ARM64 fixed XOR source and arithmetic tests: PASS")
