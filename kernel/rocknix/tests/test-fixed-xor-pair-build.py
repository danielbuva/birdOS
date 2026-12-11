#!/usr/bin/env python3
"""Identity and corruption gates for the fixed-XOR boot pair."""

from __future__ import annotations

import importlib.util
import pathlib
import shutil
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[3]
VERIFIER = ROOT / "kernel/rocknix/verify-fixed-xor-pair-build.py"
TRANSFORM = ROOT / "kernel/rocknix/transform-uboot-fixed-xor-kernel.py"
BUILDER = ROOT / "kernel/rocknix/build-no-raid6-benchmark-pair.sh"
INSTALLER = ROOT / "firmware/mac-install-no-raid6-benchmark-pair.sh"
PUBLICATION = ROOT / "kernel/work/bird-fixed-xor-pair"


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def rejected(directory: pathlib.Path, expected: str) -> None:
    result = subprocess.run(
        [sys.executable, str(VERIFIER), "--verify-output", str(directory)],
        text=True,
        capture_output=True,
    )
    assert result.returncode != 0, "corrupt boot-pair authority was accepted"
    assert expected in result.stderr, result.stderr


def corrupt(path: pathlib.Path) -> None:
    data = bytearray(path.read_bytes())
    data[0] ^= 1
    path.write_bytes(data)


def main() -> None:
    transform = load("bird_fixed_xor_transform", TRANSFORM)
    assert transform.LZ4_KERNEL_BYTES == 17_563_981
    assert transform.LZ4_KERNEL_SIZE_HEX == "0x10c014d"

    verifier = load("bird_fixed_xor_verifier", VERIFIER)
    assert verifier.EXPECTED_PREDECESSOR_DIFF == {
        284_511: (ord("5"), ord("1")),
        284_512: (ord("9"), ord("4")),
        284_513: (ord("2"), ord("d")),
    }
    assert verifier.KERNEL_SHA256 == (
        "933a075505320a599006511005435061f494f95a369dfbdec793205393525b7a"
    )
    assert verifier.LZ4_SHA256 == (
        "389491bcafc3e50e3e6ce24e3739c3c7c5c9d2a85a86bb4f5d13641a15f475b6"
    )

    builder = BUILDER.read_text(encoding="utf-8")
    for required in (
        "BIRD_BOOT_PAIR_PROFILE",
        "fixed-xor)",
        "rocknix-source-fixed-xor-a/build/Image",
        "transform-uboot-fixed-xor-kernel.py",
        "verify-fixed-xor-pair-build.py",
        'require_hash "$KERNEL_A" "$KERNEL_SHA"',
        'require_hash "$BOUND_TRANSFORM" "$BOUND_TRANSFORM_SHA"',
        'require_hash "$VERIFIER" "$VERIFIER_SHA"',
    ):
        assert required in builder
    for forbidden in ("diskutil", "/dev/disk", "/dev/rdisk", "mac-install"):
        assert forbidden not in builder

    installer = INSTALLER.read_text(encoding="utf-8")
    for required in (
        "BIRD_BOOT_PAIR_PROFILE",
        "fixed-xor)",
        "--restore-deferred-wifi",
        "predecessor-deferred-wifi-prefix-16m.bin",
        "fixed-xor-pair-prefix-16m.bin",
        "predecessor-deferred-wifi.bin",
        "fixed-xor-pair.bin",
        "SECTOR_INDEX=571",
        'of="/dev/r${WHOLE}"',
        "recover_original",
    ):
        assert required in installer
    for forbidden in ("/Volumes/BIRD/KERNEL", "s1", "s5", "s6"):
        assert forbidden not in installer

    if not PUBLICATION.is_dir():
        print("Fixed-XOR pair tests: PASS (publication unavailable)")
        return
    subprocess.run(
        [sys.executable, str(VERIFIER), "--verify-output", str(PUBLICATION)],
        check=True,
    )
    with tempfile.TemporaryDirectory(prefix="bird-fixed-xor-pair-test-") as temp:
        root = pathlib.Path(temp)
        cases = (
            ("candidate", "fixed-xor-pair.bin"),
            ("prefix", "fixed-xor-pair-prefix-16m.bin"),
            ("kernel", "KERNEL.lz4"),
            (
                "source-authority",
                "source-kernel-fixed-xor-lz4.tsv",
            ),
        )
        for label, name in cases:
            candidate = root / label
            shutil.copytree(PUBLICATION, candidate)
            corrupt(candidate / name)
            rejected(candidate, "checksum mismatch")
        # Even a recomputed manifest cannot authorize altered retained base bytes.
        candidate = root / "resealed-predecessor"
        shutil.copytree(PUBLICATION, candidate)
        name = "predecessor-deferred-wifi.bin"
        corrupt(candidate / name)
        manifest = candidate / "sha256sums.txt"
        import hashlib
        rows = manifest.read_text().splitlines()
        manifest.write_text("".join(
            (hashlib.sha256((candidate / name).read_bytes()).hexdigest() + "  " + name
             if row.endswith("  " + name) else row) + "\n" for row in rows))
        rejected(candidate, "published predecessor changed")
    print("Fixed-XOR pair tests: PASS")


if __name__ == "__main__":
    main()
