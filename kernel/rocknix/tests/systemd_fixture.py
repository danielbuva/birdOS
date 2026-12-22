"""Discover the host C/systemd facility without assuming /usr/include."""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def skip(reason):
    print(f"SKIP: {reason}")
    raise SystemExit(77)


def systemd_flags():
    """Return (compiler, cflags, ldflags) for a working host-only link.

    Honor pkg-config's normal rootless sysroot/pkgconfig variables, plus the
    compiler's normal header and library search paths. Never classify arbitrary
    fixture compilation failures as missing facilities.
    """
    if not sys.platform.startswith("linux"):
        skip("save fixture needs Linux")
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
    if not cc or not shutil.which(cc):
        skip("save fixture needs a host C compiler")

    cflags, ldflags = [], ["-lsystemd"]
    pkg = shutil.which("pkg-config")
    if pkg and subprocess.run([pkg, "--exists", "libsystemd"],
                              capture_output=True).returncode == 0:
        cflags = shlex.split(subprocess.check_output(
            [pkg, "--cflags", "libsystemd"], text=True))
        ldflags = shlex.split(subprocess.check_output(
            [pkg, "--libs", "libsystemd"], text=True))

    # Compile and link a known-good tiny program, not bird-scope. An error
    # building the actual fixture after this control remains a hard failure.
    source = """#include <stddef.h>
#include <systemd/sd-bus.h>
int main(void) {
    sd_bus *bus = NULL;
    int rc = sd_bus_new(&bus);
    sd_bus_unref(bus);
    return rc < 0;
}
"""
    with tempfile.TemporaryDirectory() as folder:
        program = Path(folder) / "systemd-probe"
        probe = subprocess.run([cc, *cflags, "-x", "c", "-", "-o", program, *ldflags],
                               input=source, text=True, capture_output=True)
        if probe.returncode:
            error = probe.stderr
            missing = next((line for line in error.splitlines()
                            if ("systemd/sd-bus.h" in line and
                                ("No such file or directory" in line or
                                 "file not found" in line))
                            or "cannot find -lsystemd" in line
                            or "library not found for -lsystemd" in line
                            or "unable to find library -lsystemd" in line), None)
            if missing:
                skip("save fixture cannot compile/link libsystemd: " + missing.strip())
            sys.stderr.write(error)
            probe.check_returncode()

        # sd_bus_new only allocates the handle; do not open a real bus. Probe
        # runtime linking too, so extracted headers alone don't hide loader
        # failures. Other failures remain hard failures, as above.
        linked = subprocess.run([program], text=True, capture_output=True)
        if linked.returncode:
            error = linked.stderr
            if ("libsystemd.so" in error and
                    "error while loading shared libraries" in error and
                    "No such file or directory" in error):
                skip("save fixture cannot load libsystemd: " + error.strip().splitlines()[0])
            sys.stderr.write(error)
            linked.check_returncode()
    return cc, cflags, ldflags
