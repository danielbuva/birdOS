#!/usr/bin/env python3
"""Verify and publish the fixed RG34XX-SP fixed-XOR boot pair."""

from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE_VERIFIER = ROOT / "kernel/rocknix/verify-no-raid6-benchmark-pair-build.py"
SOURCE_AUTHORITY = (
    ROOT
    / "kernel/rocknix/source-kernel-fixed-xor-lz4.tsv"
)
SOURCE_AUTHORITY_SHA256 = "d8179c297c472f6ad802685c9c40f65deaeac0f19dec43180660b9a991240acb"
KERNEL_A = ROOT / "kernel/work/rocknix-source-fixed-xor-a/build/Image"
PREDECESSOR_DIR = ROOT / "kernel/work/bird-deferred-wifi-pair-20260830-v3"
PREDECESSOR_COMBINED_SHA256 = "d0a9fcab2c7908c44febe1d387d99dc1916ff0d6b6dcb4a398c7df77a9a7a3e8"
PREDECESSOR_PREFIX_SHA256 = "b1a27dda2742c8982be848aef35db1f8e340c0feb24aaeeca94028d10b02ae2d"
RAW_OFFSET = 8192
PREFIX_BYTES = 16 * 1024 * 1024
KERNEL_BYTES = 30_926_856
KERNEL_SHA256 = "933a075505320a599006511005435061f494f95a369dfbdec793205393525b7a"
LZ4_BYTES = 17_563_981
LZ4_SHA256 = "389491bcafc3e50e3e6ce24e3739c3c7c5c9d2a85a86bb4f5d13641a15f475b6"
CANDIDATE_PREFIX_SHA256 = "48cc625cb10b4d286937dd9dd856e3a5149cbd2ec4313f699aa5cec052ea9008"
EXPECTED = {'combined': (411977,
              'ae2518e9374919d6496db6b3ff1d8442717642901faceb48433f7f961b806973'),
 'fit': (371017, '9e511148dac7e960a465cdd594c7aefb1780315de95e670d5b03f055015369c8'),
 'uboot': (292168, '947a74365740befe8ae9c1a166e677068a9c9038a903d9fabd6b9d9420025566'),
 'config': (46812, 'c608c2590d96a094da00ff8cc89ada4fe11c1c10ea673bcb4346f0ab7bc0a2e1'),
 'spl': (40960, '0bef5378bc25e4597512fc302f90fa6afe994e3eff09a7a6d16fc3e95b95f26c'),
 'dtb': (35784, 'ba3a4f905c893dcc19bd8020990c485576f8911cef97555f04843e3423d4c589')}
EXPECTED_COMBINED_DIFF = {284511: (56, 49), 284512: (48, 52), 284513: (98, 100)}
EXPECTED_PREDECESSOR_DIFF = {284511: (53, 49), 284512: (57, 52), 284513: (50, 100)}
PUBLISHED = {
    "authority.tsv",
    "fixed-xor-pair.bin",
    "fixed-xor-pair-prefix-16m.bin",
    "fixed-command-closure-base.bin",
    "fixed-command-closure-base-prefix-16m.bin",
    "predecessor-deferred-wifi.bin",
    "predecessor-deferred-wifi-prefix-16m.bin",
    "KERNEL.lz4",
    "source-kernel-fixed-xor-lz4.tsv",
    "build.config",
    "u-boot.bin",
    "spl.bin",
    "control.dtb",
    "sha256sums.txt",
}


def load_base():
    spec = importlib.util.spec_from_file_location("bird_pair_base", BASE_VERIFIER)
    if spec is None or spec.loader is None:
        raise SystemExit("error: could not load boot-pair base verifier")
    module = importlib.util.module_from_spec(spec)
    sys.modules["bird_pair_base"] = module
    spec.loader.exec_module(module)
    module.SOURCE_AUTHORITY = SOURCE_AUTHORITY
    module.KERNEL_BYTES = KERNEL_BYTES
    module.KERNEL_SHA256 = KERNEL_SHA256
    module.LZ4_BYTES = LZ4_BYTES
    module.LZ4_SHA256 = LZ4_SHA256
    module.CANDIDATE_PREFIX_SHA256 = CANDIDATE_PREFIX_SHA256
    module.EXPECTED = EXPECTED
    module.EXPECTED_COMBINED_DIFF = EXPECTED_COMBINED_DIFF
    return module


BASE = load_base()


def verify_source_authority() -> None:
    if BASE.sha256(BASE.read(SOURCE_AUTHORITY)) != SOURCE_AUTHORITY_SHA256:
        BASE.fail("fixed-XOR source authority identity changed")


def verify_card_target(bird: pathlib.Path, action: str) -> None:
    """Read-only selected-kernel gate; caller holds the exact card lock."""
    core = BASE.load_module("bird_fixed_xor_release", ROOT / "kernel/rocknix/dev-release-tool.py")
    core.require_directory(bird, "BIRD volume")
    for path in bird.iterdir():
        name = path.name.casefold()
        if name in {"bird-dev", "bird-dev-cleanup.tsv"} or name.startswith(".bird-dev-cleanup.tsv.dev-new."):
            BASE.fail("mutable development or cleanup state blocks paired U-Boot")
    releases = bird / "bird-releases"
    core.require_directory(releases, "immutable releases")
    for path in releases.iterdir():
        if path.name.casefold() == "dev-current" or path.name.casefold().startswith(".dev-current.new."):
            BASE.fail("mutable development release blocks paired U-Boot")
    core.require_directory(bird / "extlinux", "selector directory")
    selector_path = bird / "extlinux/extlinux.conf"
    selector = BASE.read(selector_path)
    if len(selector) > core.MAX_SELECTOR_BYTES:
        BASE.fail("selector exceeds fixed bound")
    release_id = core.parse_selector(selector)
    if (not release_id or
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", release_id) or
            core.is_dev_release_id(release_id)):
        BASE.fail("paired U-Boot requires an immutable selected release")
    core.verify_selector_for_release(selector, release_id)
    release = releases / release_id
    manifest = core.verify_release(release, release_id, synthetic_modes=True)
    if action == "--install":
        expected_frame, expected_authority, authority_name = LZ4_SHA256, SOURCE_AUTHORITY_SHA256, SOURCE_AUTHORITY.name
    elif action == "--restore-deferred-wifi":
        expected_frame = "05f3b40c4d1c2b4255745b9814052b9e1d091f22f9bd1499a5841b41b24771bc"
        expected_authority = "9469c0832d135340ff7839244dbe9ef42add6edb7f66b034a4a11e434fd14041"
        authority_name = "source-kernel-irq-buttons-no-raid6-deferred-wifi-lz4.tsv"
    else:
        BASE.fail("unsupported fixed-XOR pair action")
    if (BASE.sha256(BASE.read(release / "KERNEL")) != expected_frame or
            manifest.input_digests.get(authority_name) != expected_authority):
        BASE.fail("selected immutable kernel does not match the requested U-Boot bound")


def authority(prefix: bytes) -> bytes:
    rows = (
        ("schema", "bird-fixed-xor-boot-pair-v1"),
        ("review-state", "reviewed-host-candidate"),
        ("classification", "production-successor"),
        ("why-before", "generic-arm64-xor-calibrated-routines-for-unknown-cpus"),
        ("why-change", "select-observed-upstream-32regs-without-calibration"),
        ("predecessor", "accepted-deferred-wifi-pair"),
        ("predecessor-sha256", PREDECESSOR_COMBINED_SHA256),
        ("predecessor-prefix-sha256", PREDECESSOR_PREFIX_SHA256),
        ("candidate-sha256", EXPECTED["combined"][1]),
        ("candidate-prefix-sha256", BASE.sha256(prefix)),
        ("uboot-changed-byte-count", "3"),
        ("uboot-change", "kernel_comp_size:0x10c0592-to-0x10c014d-only"),
        ("resolved-config-byte-identical", "yes"),
        ("spl-byte-identical", "yes"),
        ("control-dtb-byte-identical", "yes"),
        ("kernel-sha256", KERNEL_SHA256),
        ("kernel-bytes", str(KERNEL_BYTES)),
        ("lz4-sha256", LZ4_SHA256),
        ("lz4-bytes", str(LZ4_BYTES)),
        ("producer-roundtrip", "exact"),
        ("kernel-comp-size", "0x10c014d"),
        ("repeat-byte-identical", "yes"),
        ("card-write", "none"),
        ("hardware-result", "pending"),
    )
    return b"".join(f"{key}\t{value}\n".encode() for key, value in rows)


def publish(build: dict[str, bytes], frame: bytes, prefix: bytes, output: pathlib.Path) -> None:
    verify_source_authority()
    if output.exists() or output.is_symlink():
        BASE.fail(f"refusing to replace output: {output}")
    with tempfile.TemporaryDirectory(prefix=".bird-fixed-xor-pair-", dir=output.parent) as temp:
        stage = pathlib.Path(temp) / "publication"
        stage.mkdir()
        files = {
            "authority.tsv": authority(prefix),
            "fixed-xor-pair.bin": build["combined"],
            "fixed-xor-pair-prefix-16m.bin": prefix,
            "fixed-command-closure-base.bin": BASE.read(BASE.BASE_DIR / "fixed-command-closure.bin"),
            "fixed-command-closure-base-prefix-16m.bin": BASE.read(BASE.BASE_DIR / "fixed-command-closure-prefix-16m.bin"),
            "predecessor-deferred-wifi.bin": BASE.read(PREDECESSOR_DIR / "deferred-wifi-pair.bin"),
            "predecessor-deferred-wifi-prefix-16m.bin": BASE.read(PREDECESSOR_DIR / "deferred-wifi-pair-prefix-16m.bin"),
            "KERNEL.lz4": frame,
            SOURCE_AUTHORITY.name: BASE.read(SOURCE_AUTHORITY),
            "build.config": build["config"],
            "u-boot.bin": build["uboot"],
            "spl.bin": build["spl"],
            "control.dtb": build["dtb"],
        }
        for name, data in files.items():
            (stage / name).write_bytes(data)
        (stage / "sha256sums.txt").write_bytes(
            b"".join(
                f"{BASE.sha256(data)}  {name}\n".encode()
                for name, data in sorted(files.items())
            )
        )
        verify_output(stage)
        stage.rename(output)


def verify_predecessor_successor(combined: bytes) -> None:
    predecessor = BASE.read(PREDECESSOR_DIR / "deferred-wifi-pair.bin")
    BASE.exact(
        predecessor,
        EXPECTED["combined"][0],
        PREDECESSOR_COMBINED_SHA256,
        "accepted deferred-Wi-Fi U-Boot",
    )
    prefix = BASE.read(PREDECESSOR_DIR / "deferred-wifi-pair-prefix-16m.bin")
    BASE.exact(prefix, PREFIX_BYTES, PREDECESSOR_PREFIX_SHA256, "accepted deferred-Wi-Fi prefix")
    differences = {
        index: (before, after)
        for index, (before, after) in enumerate(zip(predecessor, combined))
        if before != after
    }
    if len(predecessor) != len(combined) or differences != EXPECTED_PREDECESSOR_DIFF:
        BASE.fail(f"U-Boot changed outside the exact deferred-Wi-Fi bound: {differences}")


def verify_output(directory: pathlib.Path) -> None:
    verify_source_authority()
    if directory.is_symlink() or not directory.is_dir():
        BASE.fail(f"unsafe or missing authority directory: {directory}")
    if {path.name for path in directory.iterdir()} != PUBLISHED:
        BASE.fail("boot-pair authority inventory changed")
    rows = BASE.read(directory / "sha256sums.txt").decode().splitlines()
    expected_files = PUBLISHED - {"sha256sums.txt"}
    found = set()
    for row in rows:
        fields = row.split("  ", 1)
        if len(fields) != 2 or fields[1] in found or fields[1] not in expected_files:
            BASE.fail("boot-pair checksum inventory is malformed")
        if len(fields[0]) != 64 or BASE.sha256(BASE.read(directory / fields[1])) != fields[0]:
            BASE.fail(f"boot-pair checksum mismatch: {fields[1]}")
        found.add(fields[1])
    if found != expected_files:
        BASE.fail("boot-pair checksum inventory is incomplete")
    combined = BASE.read(directory / "fixed-xor-pair.bin")
    build = {
        "combined": combined,
        "fit": combined[EXPECTED["spl"][0] :],
        "uboot": BASE.read(directory / "u-boot.bin"),
        "config": BASE.read(directory / "build.config"),
        "spl": BASE.read(directory / "spl.bin"),
        "dtb": BASE.read(directory / "control.dtb"),
    }
    for name, (size, digest) in EXPECTED.items():
        BASE.exact(build[name], size, digest, f"published {name}")
    verify_predecessor_successor(build["combined"])
    for published, original in (
        ("predecessor-deferred-wifi.bin", PREDECESSOR_DIR / "deferred-wifi-pair.bin"),
        ("predecessor-deferred-wifi-prefix-16m.bin", PREDECESSOR_DIR / "deferred-wifi-pair-prefix-16m.bin"),
        ("fixed-command-closure-base.bin", BASE.BASE_DIR / "fixed-command-closure.bin"),
        ("fixed-command-closure-base-prefix-16m.bin", BASE.BASE_DIR / "fixed-command-closure-prefix-16m.bin"),
    ):
        if BASE.read(directory / published) != BASE.read(original):
            BASE.fail(f"published predecessor changed: {published}")
    _, prefix = BASE.verify_exact_successor(build)
    if BASE.read(directory / "fixed-xor-pair-prefix-16m.bin") != prefix:
        BASE.fail("published candidate prefix changed")
    if BASE.read(directory / SOURCE_AUTHORITY.name) != BASE.read(SOURCE_AUTHORITY):
        BASE.fail("published source-kernel authority changed")
    BASE.verify_kernel_pair(KERNEL_A.read_bytes(), BASE.read(directory / "KERNEL.lz4"), build["uboot"])
    if BASE.read(directory / "authority.tsv") != authority(prefix):
        BASE.fail("published boot-pair authority record changed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-a", type=pathlib.Path)
    parser.add_argument("--build-b", type=pathlib.Path)
    parser.add_argument("--kernel-a", type=pathlib.Path)
    parser.add_argument("--kernel-b", type=pathlib.Path)
    parser.add_argument("--lz4-a", type=pathlib.Path)
    parser.add_argument("--lz4-b", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path)
    parser.add_argument("--verify-output", type=pathlib.Path)
    parser.add_argument("--verify-card-target", type=pathlib.Path)
    parser.add_argument("--action", choices=("install", "restore-deferred-wifi"))
    args = parser.parse_args()
    verify_source_authority()
    if args.verify_card_target is not None:
        if args.action is None or args.verify_output is not None or any(
            getattr(args, name) is not None
            for name in ("build_a", "build_b", "kernel_a", "kernel_b", "lz4_a", "lz4_b", "output")
        ):
            BASE.fail("card target verification requires only action and BIRD path")
        verify_card_target(args.verify_card_target, "--" + args.action)
        print("Fixed-XOR selected immutable kernel and no-dev boundary: VERIFIED")
        return
    if args.action is not None:
        BASE.fail("action requires card target verification")
    if args.verify_output is not None:
        if any(
            getattr(args, name) is not None
            for name in ("build_a", "build_b", "kernel_a", "kernel_b", "lz4_a", "lz4_b", "output")
        ):
            BASE.fail("verify-output cannot be combined with publication arguments")
        verify_output(args.verify_output)
        print("Fixed-XOR boot pair: VERIFIED")
        return
    values = (
        args.build_a,
        args.build_b,
        args.kernel_a,
        args.kernel_b,
        args.lz4_a,
        args.lz4_b,
        args.output,
    )
    if any(value is None for value in values):
        BASE.fail("both builds, kernels, LZ4 frames and output are required")
    first, second = BASE.load_build(args.build_a), BASE.load_build(args.build_b)
    if first != second:
        BASE.fail("isolated U-Boot builds are not byte-identical")
    verify_predecessor_successor(first["combined"])
    kernel_a, kernel_b = BASE.read(args.kernel_a), BASE.read(args.kernel_b)
    frame_a, frame_b = BASE.read(args.lz4_a), BASE.read(args.lz4_b)
    if kernel_a != kernel_b or frame_a != frame_b:
        BASE.fail("isolated kernel or LZ4 outputs are not byte-identical")
    _, prefix = BASE.verify_exact_successor(first)
    BASE.verify_kernel_pair(kernel_a, frame_a, first["uboot"])
    publish(first, frame_a, prefix, args.output)
    print(f"Fixed-XOR boot pair: VERIFIED AND PUBLISHED to {args.output}")


if __name__ == "__main__":
    main()
