#!/usr/bin/env python3
"""Exercise the privacy CLI against an actual clean and contaminated layout-A file."""
from collections import Counter
import gzip
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"kernel/rocknix/provision"))
from image import assemble_files, empty_data
from layout import STORAGE, geometry
from offline import LATE, together

# No usable private key, network, identity or commercial game is involved.
PLANTS = (
    ("BIRD", "dev/authorized_keys", "fixture-key\n", "SSH or developer key"),
    ("BIRD", "notes.pem", "-----BEGIN PRIVATE KEY-----\nMOCK\n", "private key"),
    ("BIRD", "logs/previous.log", "fixture log\n", "log"),
    ("DATA", "ROMS/GB/example.gb", "fixture game bytes", "game, BIOS or personal catalog"),
    ("DATA", "ROMS/bios/example.bin", "fixture BIOS bytes", "game, BIOS or personal catalog"),
    ("DATA", "Saves/GB/example.sav", "fixture progress", "save or state"),
    ("DATA", "Bird/library.sqlite", "fixture catalog", "game, BIOS or personal catalog"),
    ("SYSTEM", "etc/hostname", "fixture-host\n", "machine or host identity"),
    ("SYSTEM", "etc/machine-id", "fixture-machine-id\n", "machine or host identity"),
    ("SYSTEM", "etc/passwd", "fixture:x:1000:1000::/home/fixture:/bin/sh\n", "developer login"),
    ("SYSTEM", "etc/shadow", "root:fixture-hash:1:0:99999:7:::\n", "developer login"),
    ("SYSTEM", "etc/ssh/ssh_host_ed25519_key", "fixture host key", "SSH or developer key"),
    ("STORAGE", "etc/wpa_supplicant.conf", "network={\n ssid=\"fixture-network\"\n}\n", "Wi-Fi profile"),
    ("STORAGE", "var/log/service", "fixture log\n", "log"),
)


def check(dirty):
    parent = os.environ.get("BIRD_IMAGE_TEST_TMP")
    with tempfile.TemporaryDirectory(prefix="bird-privacy-fixture-", dir=parent) as td:
        work = Path(td)
        roots = {area: work/name for area, name in
                 (("BIRD", "boot"), ("SYSTEM", "sys-tree"), ("STORAGE", "storage-tree"))}
        for root in roots.values():
            root.mkdir()
        roots["DATA"] = empty_data(work, "A")
        (roots["BIRD"]/"notice.txt").write_text("rootless synthetic privacy fixture\n")
        expected = Counter()
        if dirty:
            for area, name, contents, category in PLANTS:
                path = roots[area]/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(contents)
                expected[area, category] += 1
        early = work/"early"
        (early/"root/.ssh").mkdir(parents=True)
        if dirty:
            (early/"root/.ssh/authorized_keys").write_text("fixture early boot key\n")
            expected["BIRD early", "SSH or developer key"] += 5  # once in each joined archive, in two files, and in the second one's other half
        names = subprocess.check_output(["find", ".", "-print0"], cwd=early)
        archive = subprocess.check_output(["cpio", "-0o", "-H", "newc", "--quiet"],
                                          cwd=early, input=names)
        front = gzip.compress(archive + bytes(-len(archive) % 512) + archive, mtime=0)
        (roots["BIRD"]/"bird-initramfs.cpio.gz").write_bytes(front)
        # The same with a kernel's late part behind it, as a build with a split kernel has it.
        code = b"synthetic code" + subprocess.check_output(["zstd", "-q", "-c", "--no-check"], input=archive) + b"more"
        late = LATE + len(code).to_bytes(8, "little") + bytes(32) + hashlib.sha256(code).digest()[:16] + code
        (roots["BIRD"]/"split.cpio.gz").write_bytes(together(front, late))
        # An emulator part and a look, each a filesystem of its own.
        for number, (kind, planted) in enumerate((("runtime/v6.23-fixture/packs/part.birdpack", "etc/wpa_supplicant.conf"),
                                                  ("apps/look.birdapp", "saves/example.sav"))):
            inside = work/f"packed-{number}"
            (inside/planted).parent.mkdir(parents=True)
            (inside/"notice.txt").write_text("synthetic\n")
            if dirty:
                (inside/planted).write_text('network={\n ssid="fixture-network"\n}\n')
                expected["DATA packed", ("Wi-Fi profile", "save or state")[number]] += 1
            packed = roots["DATA"]/"Bird"/kind
            packed.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["mksquashfs", inside, packed, "-processors", "1", "-no-progress", "-quiet"], check=True)
        target = roots["DATA"]/"Bird/runtime/v6.23-fixture/ROCKNIX-SYSTEM"
        target.parent.mkdir(exist_ok=True)
        subprocess.run(["mksquashfs", roots["SYSTEM"], target, "-processors", "1",
                        "-no-progress", "-quiet"], check=True)
        subprocess.run(["mke2fs", "-t", "ext4", "-q", "-d", roots["STORAGE"],
                        roots["DATA"]/STORAGE, "16M"], check=True)
        (work/"uboot.bin").write_bytes(b"synthetic raw bytes, not a loader\n" * 32)
        output = work/"fixture.img"
        assemble_files(work, geometry("A", 15_624_999), output, host_fs=True)
        before = output.stat().st_mtime_ns
        proc = subprocess.run([sys.executable, "-B", HERE/"check-card-image-privacy.py", output],
                              text=True, capture_output=True)
        assert output.stat().st_mtime_ns == before, "auditor modified the image"
        if dirty:
            assert proc.returncode == 1, proc.stdout + proc.stderr
            assert set(proc.stdout.splitlines()) == {
                f"FOUND {area}: {category} ({count})" for (area, category), count in expected.items()
            }, proc.stdout
            assert "fixture-network" not in proc.stdout + proc.stderr
        else:
            assert proc.returncode == 0 and proc.stdout.startswith("PASS:"), proc.stdout + proc.stderr
        print(f"PASS privacy image fixture ({str(sum(expected.values())) + ' planted indicators' if dirty else 'clean'})")


if __name__ == "__main__":
    check(False)
    check(True)
