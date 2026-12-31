#!/usr/bin/env python3
"""V1k: compile/link actual Remote Access recipe, never run it.

BIRD_REMOTE_SDK points to the extracted official signed Debian 13 ARM64
libcrypt-dev and libcrypt1 1:4.4.38-1 packages. Verified package SHA256:
eec6d4658495cdb8ce505cad91e0918edb8086677f280f3851c07ccd70543054
b9aaa808aa3812b3de3e54eb5dfb16762c1779db032604abef2354c02fdc29b8.
No credentials, service, network, program execution, or real device.
"""
import hashlib
import os
from pathlib import Path
import runpy
import sys

helper = runpy.run_path(str(Path(__file__).with_name("test-transfer-default-device-build.py")))
sdk = os.environ.get("BIRD_REMOTE_SDK")
if not sdk:
    print("SKIP: verified extracted ARM64 libcrypt SDK required")
    sys.exit(77)
sdk = Path(sdk).resolve()
header = sdk / "usr/include/crypt.h"
library = sdk / "usr/lib/aarch64-linux-gnu/libcrypt.a"
assert hashlib.sha256(header.read_bytes()).hexdigest() == (
    "6f0623e910155766feb1b4c728591c9d446de81a454b860c0d553300d72e2b7c")
assert hashlib.sha256(library.read_bytes()).hexdigest() == (
    "4473e7002e0a036a8164ee547277e2f4bb2801d77f8e9b22c053562a2d866ca3")
cc = helper["checked_cc"]() + ["-isystem", str(header.parent), "-L" + str(library.parent)]
helper["compare_recipe"]("remote-access", "remote", cc)
