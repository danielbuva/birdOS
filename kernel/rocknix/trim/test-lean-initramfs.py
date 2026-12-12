#!/usr/bin/env python3
"""Check Tier 1 archive policy, offline transforms and real source builds."""

import hashlib
from pathlib import Path
import runpy
import subprocess


HERE = Path(__file__).resolve().parent
tool = runpy.run_path(str(HERE / "make-lean-initramfs.py"))


def record(name, payload=b""):
    name = name.encode() + b"\0"
    fields = (1, 0o100644, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(name), 0)
    header = b"070701" + b"".join(b"%08x" % n for n in fields)
    return header + name + bytes(-(110 + len(name)) % 4) + payload + bytes(-len(payload) % 4)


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
    print("ok - exact archive removals, retained bytes, padding and drift refusals")


def test_builder_options():
    # Stop at the fixed-XOR prerequisite even for a valid archive policy.
    # This must work without the pinned sources, Docker or a build directory.
    env = dict(HOME=str(Path.home()), LEAN_EMBEDDED_INITRAMFS="1", PRUNE_EMBEDDED_INITRAMFS="1",
               EMBEDDED_INITRAMFS_COMPRESSION="none", TRIM_TIER="1", FIXED_XOR="0")
    for override, reason in [
        (dict(LEAN_EMBEDDED_INITRAMFS="2"), "LEAN_EMBEDDED_INITRAMFS must be"),
        (dict(TRIM_TIER="2"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(PRUNE_EMBEDDED_INITRAMFS="0"), "LEAN_EMBEDDED_INITRAMFS requires"),
        (dict(EMBEDDED_INITRAMFS_COMPRESSION="gzip"), "LEAN_EMBEDDED_INITRAMFS requires"),
        ({}, "TRIM_TIER requires FIXED_XOR"),
    ]:
        result = subprocess.run(["sh", str(HERE.parent / "build-source-reference.sh")],
                                env={**env, **override}, capture_output=True, text=True)
        assert result.returncode == 1 and reason in result.stderr, result
    print("ok - lean source builds require the pruned, uncompressed Tier 1 archive")


def test_source_build(root):
    build = root / "build"
    if not (build / "parity.tsv").is_file():
        print(f"skip - {root.name} source build unavailable")
        return
    archive = tool["transform"]((root / "pruned-initramfs.cpio").read_bytes())
    assert (root / "lean-initramfs.cpio").read_bytes() == archive
    image = (build / "Image").read_bytes()
    assert image.count(archive) == 1
    assert len(image) < 21_506_056  # Size before compacting the Tier 1 archive.
    parity = dict(line.split("\t") for line in (build / "parity.tsv").read_text().splitlines())
    assert parity["config-trim-tier"] == "1"
    assert parity["embedded-initramfs-policy"] == "lean-v1"
    assert parity["embedded-initramfs-compression"] == "none"
    assert parity["source-kernel-sha256"] == hashlib.sha256(image).hexdigest()
    print(f"ok - {root.name} embeds the compact archive exactly once and records its policy")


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
        test_source_build(HERE.parents[1] / "work" / f"rocknix-source-trim1-lean-{suffix}")
