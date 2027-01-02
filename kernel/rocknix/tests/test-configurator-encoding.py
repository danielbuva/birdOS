#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CI2: the public configurator catalog is UTF-8, independent of host locale."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "site/catalog.json"
GENERATOR = ROOT / "configurator/build-catalog.py"


def main():
    original = CATALOG.read_bytes()
    # CPython normally coerces the C locale or enables UTF-8 mode. Explicitly
    # disable both automatic choices to exercise a non-UTF-8 default without
    # requiring any particular system locale installation.
    for utf8 in ("1", "0"):
        env = {**os.environ, "LC_ALL": "C", "PYTHONUTF8": utf8,
               "PYTHONCOERCECLOCALE": "0"}
        subprocess.run([sys.executable, "-B", GENERATOR, "--check"],
                       check=True, env=env, cwd=ROOT)
        assert CATALOG.read_bytes() == original
    print(f"PASS UTF-8 and ASCII default locale catalog checks; {len(original)} unchanged bytes, "
          f"SHA-256 {hashlib.sha256(original).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
