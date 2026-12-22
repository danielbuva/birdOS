#!/usr/bin/env python3
"""Normal guest contract only; mocks, no QEMU, mounts, or real fsck."""
import contextlib
import io
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
CLOUD = ROOT / "tools/cloud"
scope = runpy.run_path(str(CLOUD / "check-filesystem-normal-guest.py"))
verify, strict_fsck, Guest = scope["verify_guest"], scope["strict_fsck"], scope["Guest"]
INIT = scope["INIT"]
assert INIT.index("BIRD_TEST_DISPOSABLE=1 /normal-lifecycle") < INIT.index("umount /data")
assert INIT.index("umount /data") < INIT.index("echo BIRD_NORMAL_GUEST_OK")
assert scope["FILESYSTEMS"] == {
    "exfat": (("mkfs.exfat",), ("fsck.exfat", "-n")),
    "vfat": (("mkfs.vfat", "-F", "32"), ("fsck.vfat", "-n")),
}
subprocess.run(["sh", "-n"], input=INIT, text=True, check=True)

ok = "BIRD_EXFAT_READY\nBIRD_NORMAL_GUEST_OK\n"
verify(ok)
verify(ok.replace("\n", "\r\n"))
for wrong in (
    "BIRD_EXFAT_READY\n",
    "BIRD_NORMAL_GUEST_OK\nBIRD_EXFAT_READY\n",
    ok + "BIRD_EXFAT_READY\n",
    ok + "BIRD_NORMAL_GUEST_OK\n",
    "BIRD_EXFAT_FAIL ordinary\n" + ok,
    "BIRD_NORMAL_GUEST_FAIL unmount\n" + ok,
    ok + "Kernel panic - not syncing\n",
):
    try:
        verify(wrong)
    except AssertionError:
        pass
    else:
        raise AssertionError("accepted invalid marker sequence")

with contextlib.redirect_stdout(io.StringIO()):
    for fs in scope["FILESYSTEMS"]:
        args = [*scope["FILESYSTEMS"][fs][1], "fixture.img"]
        with patch("subprocess.run", return_value=subprocess.CompletedProcess(args, 0)) as mocked:
            strict_fsck(fs, Path("fixture.img"), "fresh")
            mocked.assert_called_once_with(args, capture_output=True, text=True)
        with patch("subprocess.run", return_value=subprocess.CompletedProcess(args, 1)):
            try:
                strict_fsck(fs, Path("fixture.img"), "after clean unmount")
            except AssertionError:
                pass
            else:
                raise AssertionError("accepted failed filesystem check")

    # Only sparse temporary regular-file setup, with all actual filesystem
    # tools and boot operations replaced by fixture callbacks.
    with tempfile.TemporaryDirectory() as tmp:
        guest = Guest.__new__(Guest)
        guest.work, guest.kernel = Path(tmp), Path("fixture-Image")
        for fs in scope["FILESYSTEMS"]:
            card = guest.work / f"normal-{fs}.img"
            events = []

            class NormalBoot:
                def run(self, *args):
                    assert args == (*scope["FILESYSTEMS"][fs][0], card)
                    assert card.stat().st_size == 64 << 20
                    events.append("format")

                def boot(self, kernel, work, path, stage, **kwargs):
                    assert (kernel, work, path, stage) == (guest.kernel, guest.work, card, "ordinary")
                    assert kwargs == {"extra": f"fs={fs}", "ok_marker": "BIRD_NORMAL_GUEST_OK"}
                    events.append("normal boot")
                    return ok

            def observed(fs_arg, path, phase):
                assert fs_arg == fs and path == card
                events.append(phase)

            guest.grow = NormalBoot()
            with patch.dict(Guest.run.__globals__, {"strict_fsck": observed}):
                guest.run(fs)
            assert events == ["format", "fresh", "normal boot", "after clean unmount"]
            assert not card.exists()


# An incorrect pinned Image identity prevents even the scratch-directory
# creation, without importing the guest builder or invoking QEMU.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    kernel, busybox, never = root / "Image", root / "busybox", root / "never"
    kernel.write_bytes(b"tiny trusted kernel fixture")
    busybox.write_bytes(b"tiny trusted busybox fixture")
    result = subprocess.run([sys.executable, "-B", CLOUD / "check-filesystem-normal-guest.py",
                             kernel, busybox, "--kernel-sha256", "0" * 64,
                             "--work-parent", never], capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and "Image digest does not match" in result.stderr
    assert not never.exists()

if sys.platform != "linux":
    print("SKIP: Linux filesystem fixture headers")
    sys.exit(77)
cc = shutil.which("cc")
if not cc:
    print("SKIP: needs a host C compiler")
    sys.exit(77)
subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-DBIRD_NORMAL_GUEST",
                "-fsyntax-only", CLOUD / "check-exfat-rename.c"], check=True)

print("PASS normal guest-only orchestration, exact terminal markers, read-only fsck gate and C syntax")
