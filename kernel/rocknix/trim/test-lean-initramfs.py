#!/usr/bin/env python3
"""Check Tier 1 archive policy, offline transforms and real source builds."""

import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
tool = runpy.run_path(str(HERE / "make-lean-initramfs.py"))


def record_header(name, size, mode=0o100644):
    name = name.encode() + b"\0"
    fields = (1, mode, 0, 0, 1, 0, size, 0, 0, 0, 0, len(name), 0)
    header = b"070701" + b"".join(b"%08x" % n for n in fields)
    return header + name + bytes(-(110 + len(name)) % 4)


def record(name, payload=b"", mode=0o100644):
    return record_header(name, len(payload), mode) + payload + bytes(-len(payload) % 4)


def reject(operation, data, reason):
    try:
        operation(data)
    except SystemExit as error:
        assert reason in str(error), error
    else:
        raise AssertionError(f"accepted invalid input ({reason})")


def test_archive():
    drop = b"".join(record(n) for n in sorted(tool["DROP"]))
    kept = record("usr/lib/libmount.so.1") + record("usr/sbin/fsck", b"libmount.so.1\0")
    kept += record("usr/share/consolefonts/spleen-6x12.psfu", b"font") + record("TRAILER!!!")
    compact = tool["compact"]
    assert compact(drop + kept) == kept + bytes(-len(kept) % 512)
    reject(compact, kept, "inventory")
    reject(compact, drop + drop + kept, "inventory")
    reject(compact, drop + record("usr/bin/foo", b"libm.so.6\0") + kept, "references")
    reject(tool["transform"], drop + kept, "pinned Tier 1")
    ext = b"".join(record(n) for n in sorted(tool["EXT_TOOLS"]))
    fat = record("usr/sbin/fsck.fat", b"fat") + record("usr/sbin/fsck.vfat", b"fsck.fat")
    expected = fat + kept
    assert compact(drop + ext + expected, fat_only=True) == expected + bytes(-len(expected) % 512)
    reject(lambda data: compact(data, fat_only=True), drop + kept, "inventory")
    reject(lambda data: compact(data, fat_only=True),
           drop + ext + record("init", b"e2fsck") + kept, "references")
    print("ok - exact archive removals, retained bytes, padding and drift refusals")


def test_builder_options():
    # Stop at the fixed-XOR prerequisite even for a valid archive policy.
    # This must work without the pinned sources, Docker or a build directory.
    env = dict(HOME=str(Path.home()), LEAN_EMBEDDED_INITRAMFS="1", PRUNE_EMBEDDED_INITRAMFS="1",
               EMBEDDED_INITRAMFS_COMPRESSION="none", TRIM_TIER="1", FIXED_XOR="0")
    for override, reason in [
        (dict(EXFAT_DIR_PLUG="2"), "EXFAT_DIR_PLUG must be"),
        (dict(EARLY_PANEL_ORIENTATION="2"), "EARLY_PANEL_ORIENTATION must be"),
        (dict(OMIT_SLAB_SYSFS="2"), "OMIT_SLAB_SYSFS must be"),
        (dict(DEFER_SD_PRESCAN_POWERUP="2"), "DEFER_SD_PRESCAN_POWERUP must be"),
        (dict(DEFER_SD_PRESCAN_POWERUP="1"), "DEFER_SD_PRESCAN_POWERUP requires DEFER_WIFI"),
        (dict(EXFAT_DIR_PLUG="1"), "TRIM_TIER requires FIXED_XOR"),
        (dict(LEAN_EMBEDDED_INITRAMFS="2"), "LEAN_EMBEDDED_INITRAMFS must be"),
        (dict(LEAN_EMBEDDED_INITRAMFS="fat"), "TRIM_TIER requires FIXED_XOR"),
        (dict(LEAN_EMBEDDED_INITRAMFS="fat", TRIM_TIER="2"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(TRIM_TIER="2"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(PRUNE_EMBEDDED_INITRAMFS="0"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="gzip"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="bad"), "EMBEDDED_INITRAMFS_COMPRESSION must be"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="zstd", LEAN_EMBEDDED_INITRAMFS="0"), "zstd requires"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="zstd", LEAN_EMBEDDED_INITRAMFS="fat"), "zstd requires"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="zstd", TRIM_TIER="2"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="zstd"), "TRIM_TIER requires FIXED_XOR"),
        ({}, "TRIM_TIER requires FIXED_XOR"),
    ]:
        result = subprocess.run(["sh", str(HERE.parent / "build-source-reference.sh")],
                                env={**env, **override}, capture_output=True, text=True)
        assert result.returncode == 1 and reason in result.stderr, result
    print("ok - lean source builds require Tier 1, zstd retains early ext repair")


def test_source_build(variant, suffix):
    root = HERE.parents[1] / "work" / f"rocknix-source-trim1-{variant}-{suffix}"
    fat_only = variant == "fat"
    build = root / "build"
    if not (build / "parity.tsv").is_file():
        print(f"skip - {root.name} source build unavailable")
        return
    source = (root / "pruned-initramfs.cpio").read_bytes()
    archive = tool["transform"](source, fat_only=fat_only)
    if fat_only:
        lean = tool["entries"](tool["transform"](source))
        assert list(tool["entries"](archive)) == [
            (name, data) for name, data in lean if name not in tool["EXT_TOOLS"]
        ]
    assert (root / "lean-initramfs.cpio").read_bytes() == archive
    image = (build / "Image").read_bytes()
    assert len(image) < 21_506_056  # Size before compacting the Tier 1 archive.
    parity = dict(line.split("\t") for line in (build / "parity.tsv").read_text().splitlines())
    assert parity["config-trim-tier"] == "1"
    assert parity["embedded-initramfs-policy"] == ("lean-fat-v1" if fat_only else "lean-v1")
    if variant == "prescan":
        assert parity["sd-power-policy"] == "removable+gpio-cd+no-pwrseq-rescan"
        assert parity["sd-power-transform-sha256"] == hashlib.sha256(
            (HERE.parent / "transform-sunxi-mmc-deferred-wifi.py").read_bytes()).hexdigest()
        assert parity["wifi-sdio-power-policy"] == "deferred-mmc-rescan"
    else:
        assert "sd-power-policy" not in parity and "sd-power-transform-sha256" not in parity
    omit_slab = variant in ("slab", "prescan")
    zstd = omit_slab or variant == "zstd"
    if zstd:
        assert parity["embedded-initramfs-compression"] == "zstd"
        assert "CONFIG_RD_ZSTD=y" in (build / "built.config").read_text().splitlines()
        frame = build / "lean-initramfs.cpio.zst"
        packed = frame.read_bytes()
        assert parity["embedded-initramfs-zstd-sha256"] == hashlib.sha256(packed).hexdigest()
        assert image.count(packed) == 1 and archive not in image
        assert subprocess.check_output(["zstd", "-qd", "-c", str(frame)]) == archive
    else:
        assert image.count(archive) == 1
        assert parity["embedded-initramfs-compression"] == "none"
        assert "embedded-initramfs-zstd-sha256" not in parity
    assert parity["source-kernel-sha256"] == hashlib.sha256(image).hexdigest()
    if zstd or variant in ("plug", "panel"):
        assert parity["exfat-dir-plug-sha256"] == hashlib.sha256(
            (HERE / "exfat-dir-plug.patch").read_bytes()).hexdigest()
    else:
        assert "exfat-dir-plug-sha256" not in parity
    if zstd or variant == "panel":
        assert parity["early-panel-orientation-sha256"] == hashlib.sha256(
            (HERE / "sun4i-panel-orientation.patch").read_bytes()).hexdigest()
    else:
        assert "early-panel-orientation-sha256" not in parity
    if zstd:
        symbols = {line.split()[-1] for line in (build / "System.map").read_text().splitlines()}
        assert {"slabinfo_open", "get_slabinfo", "ksysfs_init"} <= symbols
        diagnostics = {"slab_sysfs_init", "sysfs_slab_add", "sysfs_slab_alias",
                       "sysfs_slab_unlink", "sysfs_slab_release"}
        if omit_slab:
            assert diagnostics.isdisjoint(symbols)
            assert parity["omit-slab-sysfs-sha256"] == hashlib.sha256(
                (HERE / "omit-slab-sysfs.patch").read_bytes()).hexdigest()
        else:
            assert diagnostics <= symbols
            assert "omit-slab-sysfs-sha256" not in parity
    print(f"ok - {root.name} embeds the compact archive exactly once and records its policy")
    if root.name.endswith("-a"):
        test_guest_tools(build / "Image", fat_only, omit_slab_sysfs=omit_slab)


def test_guest_tools(image, fat_only, *, omit_slab_sysfs):
    # The interpreter, loader and early filesystem tools must all come
    # from the embedded archive. SYSTEM is separate until switch_root.
    qemu = shutil.which("qemu-system-aarch64")
    if not qemu:
        print("skip - qemu-system-aarch64 unavailable for embedded userspace boot")
        return
    script = b"""#!/usr/bin/sh
set -eu
/usr/bin/busybox mount -t devtmpfs devtmpfs /dev
/usr/bin/busybox mkdir -p /proc /sys
/usr/bin/busybox mount -t proc proc /proc
/usr/bin/busybox mount -t sysfs sysfs /sys
[ -d /sys/kernel ] && [ -d /sys/class/block ] || exit 1
/usr/bin/busybox grep -q '^kmalloc-' /proc/slabinfo
[ -s /usr/share/consolefonts/spleen-8x16.psfu ]
/usr/sbin/blkid -V
[ -x /usr/sbin/fsck.vfat ]
/usr/sbin/fsck --version
"""
    script += b"[ ! -e /sys/kernel/slab ]\n" if omit_slab_sysfs else b"[ -d /sys/kernel/slab ]\n"
    script += b"[ ! -e /usr/sbin/e2fsck ]\n" if fat_only else b"/usr/sbin/e2fsck -V\n"
    system = HERE.parents[1] / "work/rocknix-system-exact-20260701"
    data = b""
    if (system / "usr/bin/busybox").is_file():
        for path in ("sysroot", "sysroot/usr", "sysroot/usr/bin", "sysroot/usr/lib"):
            data += record(path, mode=0o040755)
        for path in ("usr/bin/busybox", "usr/lib/libm.so.6", "usr/lib/libc.so.6"):
            data += record("sysroot/" + path, (system / path).read_bytes(), 0o100755)
        hook = (HERE.parent / "stock-root/mount-storage.sh").read_bytes()
        start = hook.index(b"SYSTEM_BUSYBOX=")
        script += hook[start:hook.index(b"\n}\n", start) + 3]
        script += b"""
[ ! -e /usr/lib/libm.so.6 ]
system_busybox cmp -s /bird-check /bird-check
system_busybox chmod 0644 /bird-check
[ -z "${LD_LIBRARY_PATH:-}" ]
"""
    else:
        print("skip - extracted SYSTEM unavailable for pre-switch_root BusyBox check")
    script += b"exec /usr/bin/busybox poweroff -f\n"
    with tempfile.TemporaryDirectory() as tmp:
        overlay = Path(tmp) / "test.cpio"
        data += record("bird-check", script, 0o100755) + record("TRAILER!!!")
        overlay.write_bytes(data + bytes(-len(data) % 512))
        # Any failed check kills PID 1. panic=0 keeps the failed VM stopped
        # until the timeout, so only an actual guest power-off succeeds.
        subprocess.run([qemu, "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
                        "-m", "512", "-smp", "2", "-nodefaults", "-nographic",
                        "-nic", "none", "-kernel", str(image), "-initrd", str(overlay),
                        "-append", "rdinit=/bird-check panic=0"], check=True, timeout=15,
                       stdin=subprocess.DEVNULL)
    print("ok - lean kernel booted the embedded shell, blkid and filesystem tools in QEMU")


def test_image(build):
    image = build / "build/Image"
    if not image.is_file():
        print(f"skip - {build.name} Image unavailable")
        return
    original = image.read_bytes()
    candidate = tool["transform"](original)
    offset, length = tool["OFFSET"], tool["LENGTH"]
    archive = original[offset:offset + length]
    lean = tool["transform"](archive)
    assert candidate[:offset] == original[:offset]
    assert candidate[offset:offset + length] == lean.ljust(length, b"\0")
    assert candidate[offset + length:] == original[offset + length:]
    before = list(tool["entries"](archive))
    after = list(tool["entries"](lean))
    assert after == [(name, data) for name, data in before if name not in tool["DROP"]]
    assert len(before) - len(after) == 8
    reject(tool["transform"], candidate, "pinned Tier 1")
    print(f"ok - {build.name} keeps all bytes outside the embedded CPIO and all retained records")


if __name__ == "__main__":
    test_archive()
    test_builder_options()
    for suffix in ("a", "b"):
        test_image(HERE.parents[1] / "work" / f"rocknix-source-trim1-uart-{suffix}")
        for variant in ("lean", "plug", "panel", "zstd", "slab", "prescan", "fat"):
            test_source_build(variant, suffix)
