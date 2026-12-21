#!/usr/bin/env python3
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

SCANNER = Path(__file__).resolve().parents[3] / "tools/system/check-systemd-users.py"
if sys.platform != "linux" or not (shutil.which("readelf") or shutil.which("llvm-readelf")):
    print("SKIP: synthetic SYSTEM fixture requires Linux ELF cc and readelf")
    sys.exit(77)


def run(path):
    return json.loads(subprocess.check_output(["python3", SCANNER, path], text=True))


with tempfile.TemporaryDirectory() as scratch:
    stage = Path(scratch)
    root = stage / "SYSTEM"
    (root / "usr/bin").mkdir(parents=True)
    lib = stage / "libsystemd.so.0"
    source = stage / "lib.c"
    source.write_text("""
        int sd_notify(int unset, const char *s) { return unset; }
        int sd_journal_print(int priority, const char *s, ...) { return priority; }
    """)
    subprocess.run(["cc", "-shared", "-fPIC", "-Wl,-soname,libsystemd.so.0",
                    "-o", lib, source], check=True)
    source = stage / "client.c"
    source.write_text("""
        #include <syslog.h>
        int sd_notify(int, const char *);
        int sd_journal_print(int, const char *, ...);
        int main(void) {
            syslog(LOG_NOTICE, "%s", "/run/systemd/system");
            return sd_notify(0, "systemctl") + sd_journal_print(5, "ready");
        }
    """)
    subprocess.run(["cc", "-o", root / "usr/bin/client", source, lib], check=True)
    unit = root / "usr/lib/systemd/system/client.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Service]\nExecStart=/usr/bin/client\n")
    activation = root / "usr/share/dbus-1/system-services/org.bird.Test.service"
    activation.parent.mkdir(parents=True)
    activation.write_text("[D-BUS Service]\nName=org.bird.Test\nExec=/usr/bin/client\n")
    (unit.parent / "alias.service").symlink_to("client.service")
    (root / "outside").symlink_to(source)
    (root / "boundary").write_bytes(b"x" * (1024 * 1024) + b"/run/systemd")
    result = run(root)
    assert result["libsystemd"] == {"usr/bin/client": ["libsystemd.so.0"]}, result
    assert result["systemd_imports"] == {"usr/bin/client": ["sd_journal_print", "sd_notify"]}, result
    assert result["syslog_imports"] == {"usr/bin/client": ["syslog"]}, result
    assert result["references"] == {"/run/systemd": ["boundary", "usr/bin/client"],
                                     "systemctl": ["usr/bin/client"]}, result
    assert result["unit_files"] == [
        "usr/lib/systemd/system/alias.service", "usr/lib/systemd/system/client.service",
    ], result
    assert result["dbus_activation"] == [
        "usr/share/dbus-1/system-services/org.bird.Test.service",
    ], result
    assert result["files"] == 4, result

    if shutil.which("mksquashfs") and shutil.which("unsquashfs"):
        image = stage / "root.squashfs"
        subprocess.run(["mksquashfs", root, image, "-processors", "1", "-no-progress"],
                       stdout=subprocess.DEVNULL, check=True)
        assert result == run(image)
    else:
        print("skip - no SquashFS tools for image parity")
print("ok - ELF imports, literal references, unit links, and D-Bus activation")
