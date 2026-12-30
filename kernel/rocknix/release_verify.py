#!/usr/bin/env python3
"""Shared release-tree checks for the card fixture and early image tests.

Load it with runpy. It has no command line.
"""

from __future__ import annotations

import dataclasses
import gzip
import hashlib
import os
import tempfile
import sys
import pathlib
import re
import stat
import subprocess

MANIFEST_SCHEMA = "bird-deploy-v1"

EXPECTED_INPUTS = {
    "KERNEL",
    "PortMaster.zip",
    "PortMaster/PortMaster.sh",
    "PortMaster/funcs.txt",
    "PortMaster/harbourmaster",
    "PortMaster/mod_ROCKNIX.txt",
    "PortMaster/pugwash",
    "ROCKNIX-STORAGE",
    "ROCKNIX-SYSTEM",
    "dtb.img",
    "initramfs/busybox",
    "initramfs/init",
    "rocknix-singleadc-joypad.ko",
    "usr/bin/autostart",
}

OPTIONAL_SOURCE_KERNEL_INPUTS = {
    "source-kernel-parity.tsv",
    "source-kernel-builtin-input.tsv",
    "source-kernel-single-gpio-read.tsv",
    "source-kernel-single-input-sync.tsv",
    "source-kernel-changed-input-sync.tsv",
    "source-kernel-fixed-gpio-fastpath.tsv",
    "source-kernel-irq-buttons.tsv",
    "source-kernel-irq-buttons-lz4.tsv",
    "source-kernel-irq-buttons-no-raid6-benchmark-lz4.tsv",
    "source-kernel-irq-buttons-no-raid6-deferred-wifi-lz4.tsv",
    "source-kernel-fixed-xor-lz4.tsv",
    "source-kernel-trim1-lz4.tsv",
}

STATIC_BASE_BYTES = 852_848

CART_BOOT_PACK_GZIP_MAX = 256 * 1024

STATIC_BASE_SHA256 = "017dfa6aade7a27340bb5f92965067d3cb4c1ef948bddcb7febf6f8194b6091d"

RUNTIME_FILES = (
    "090-ui_service",
    "999-export",
    "bird-autostart",
    "bird-journald.conf",
    "essway.service",
    "rocknix.target",
    "rocknix-automount.service",
    "rocknix-autostart.service",
    "rocknix-report-stats.service",
    "NetworkManager.service",
    "iwd.service",
    "systemd-resolved.service",
    "systemd-timesyncd.service",
    "systemd-rfkill.service",
    "bird-fixed-controls.service",
    "bird-powerstate.service",
    "supervisor.sh",
    "run-content.sh",
    "bird-mpv-player.sh",
    "prepare-ports.sh",
    "verify-portmaster-provider.sh",
    "fixed-storage.sh",
    "first-frame-prep.sh",
    "capture-boot-state.sh",
    "capture-requested-diagnostics.sh",
    "capture-stage5-state.sh",
    "capture-stage5-window-counters.sh",
    "capture-stage5-window.sh",
    "bird-network.sh",
    "bird-usb-link.sh",
    "bird-fixed-control-exit.sh",
    "bird-emergency-recover.sh",
    "bird-save-config.sh",
    "bird-save-config.service",
    "bird-suspend.sh",
    "bird-restore-suspend-policy.sh",
    "bird-storage-policy.sh",
    "bird-volume.sh",
    "bird-control-osd.sh",
    "bird-fixed-sway.sh",
    "bird-fixed-platform.sh",
    "bird-fixed-logging.sh",
    "bird-fixed-pico8.sh",
    "bird-fixed-controller.sh",
    "bird-fixed-setup.sh",
    "bird-fixed-performance.sh",
    "bird-fixed-gpu-overclock.sh",
    "bird-fixed-rumble.sh",
    "bird-fixed-turbo.sh",
    "bird-controller-profile",
    "bird-suspend-policy.generated.sh",
    "bird-sleep.conf",
    "mpv-input.conf",
)

SCRIPT_RUNTIME_FILES = {
    name
    for name in RUNTIME_FILES
    if name.endswith(".sh") or name in {"090-ui_service", "999-export", "bird-autostart"}
}

class DevError(RuntimeError):
    """A deliberate fail-closed development workflow error."""

def fail(message: str) -> None:
    raise DevError(message)

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def safe_relative(value: str) -> str:
    if not value or value.startswith("/") or "\x00" in value or "\t" in value or "\n" in value:
        fail(f"unsafe manifest path: {value!r}")
    path = pathlib.PurePosixPath(value)
    if any(part in {"", ".", ".."} for part in path.parts):
        fail(f"unsafe manifest path: {value!r}")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", value):
        fail(f"unsafe manifest path: {value!r}")
    return value

def require_regular(path: pathlib.Path, description: str) -> None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        fail(f"{description} is missing: {path}")
    if not stat.S_ISREG(mode) or path.is_symlink():
        fail(f"{description} is not a safe regular file: {path}")

def require_directory(path: pathlib.Path, description: str) -> None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        fail(f"{description} is missing: {path}")
    if not stat.S_ISDIR(mode) or path.is_symlink():
        fail(f"{description} is not a safe directory: {path}")

def verify_boot_frame_static_asset(contract: pathlib.Path, asset: pathlib.Path) -> None:
    """Bind the mutable producer to the launcher's exact packed asset contract."""
    require_regular(contract, "generated boot-frame contract")
    require_regular(asset, "generated launcher static base")
    fields: dict[str, str] = {}
    try:
        lines = contract.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as error:
        fail(f"generated boot-frame contract is unreadable: {error}")
    for line in lines:
        parts = line.split("\t")
        if len(parts) != 2 or not parts[0] or parts[0] in fields:
            fail("generated boot-frame contract is malformed or duplicated")
        fields[parts[0]] = parts[1]
    size, digest = STATIC_BASE_BYTES, STATIC_BASE_SHA256
    device = os.environ.get("BIRD_DEVICE")
    if device:  # Another handheld's picture, made again here (devices/README.md).
        screen = pathlib.Path(__file__).resolve().parents[2] / "tools/device/screen.py"
        with tempfile.TemporaryDirectory() as scratch:
            made = pathlib.Path(scratch) / "base"
            subprocess.run([sys.executable, "-B", screen, "--check", "--base", made, device], check=True)
            size, digest = made.stat().st_size, sha256_file(made)
    expected = {
        "schema": "bird-boot-frame-v4",
        "static-base-layout": "fixed-visible-regions-v1",
        "early-static-asset-bytes": str(size),
        "final-root-static-asset-bytes": str(size),
        "final-root-static-asset-sha256": digest,
    }
    for key, value in expected.items():
        if fields.get(key) != value:
            fail(f"generated boot-frame contract has the wrong {key}")
    if asset.stat().st_size != size:
        fail("generated launcher static base size differs from its packed contract")
    if sha256_file(asset) != digest:
        fail("generated launcher static base digest differs from its packed contract")

@dataclasses.dataclass(frozen=True)
class SourceIdentity:
    commit: str
    state: str
    inventory: dict[str, tuple[str, int, int, str]]
    inventory_bytes: bytes

def git_bytes(root: pathlib.Path, *arguments: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(root), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        fail(
            f"could not read source identity: git {' '.join(arguments)}: "
            f"{result.stderr.decode('utf-8', 'replace').strip()}"
        )
    return result.stdout

def inventory_entry(root: pathlib.Path, relative: str) -> tuple[str, int, int, str]:
    path = root / relative
    try:
        info = path.lstat()
    except FileNotFoundError:
        return ("missing", 0, 0, "-")
    mode = stat.S_IMODE(info.st_mode)
    if stat.S_ISREG(info.st_mode):
        return ("file", mode, info.st_size, sha256_file(path))
    if stat.S_ISLNK(info.st_mode):
        target = os.readlink(path).encode("utf-8", "surrogateescape")
        return ("symlink", mode, len(target), sha256_bytes(target))
    return ("special", mode, info.st_size, "-")

def capture_source_identity(root: pathlib.Path) -> SourceIdentity:
    commit = git_bytes(root, "rev-parse", "--verify", "HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        fail("source commit is not a full lowercase object ID")
    status = git_bytes(root, "status", "--porcelain", "--untracked-files=normal").decode(
        "utf-8", "surrogateescape"
    ).rstrip("\n")
    untracked = sorted(
        item
        for item in git_bytes(root, "ls-files", "--others", "--exclude-standard", "-z")
        .decode("utf-8", "surrogateescape")
        .split("\0")
        if item
    )
    fingerprint = bytearray((status + "\n").encode("utf-8", "surrogateescape"))
    fingerprint.extend(git_bytes(root, "diff", "--binary", "HEAD", "--"))
    for relative in untracked:
        kind, mode, size, digest = inventory_entry(root, relative)
        if kind == "file":
            fingerprint.extend(
                f"untracked\t{relative}\t{mode:o}\t{size}\t{digest}\n".encode(
                    "utf-8", "surrogateescape"
                )
            )
    state = "clean" if not status else f"dirty:{sha256_bytes(bytes(fingerprint))}"

    paths = set(
        item
        for item in git_bytes(root, "ls-files", "-c", "-o", "--exclude-standard", "-z")
        .decode("utf-8", "surrogateescape")
        .split("\0")
        if item
    )
    inventory = {relative: inventory_entry(root, relative) for relative in sorted(paths)}
    lines = ["schema\tbird-source-inventory-v1"]
    for relative, (kind, mode, size, digest) in inventory.items():
        lines.append(f"path\t{relative}\t{kind}\t{mode:o}\t{size}\t{digest}")
    inventory_bytes = ("\n".join(lines) + "\n").encode("utf-8", "surrogateescape")
    return SourceIdentity(commit, state, inventory, inventory_bytes)

@dataclasses.dataclass
class Manifest:
    release: str
    source_commit: str
    source_state: str
    inputs: list[str]
    dirs: list[tuple[str, str]]
    files: list[tuple[str, str, int, str]]
    artifacts: dict[str, tuple[str, str]]
    packed: list[tuple[str, str, int, str]] = dataclasses.field(default_factory=list)

    @property
    def file_modes(self) -> dict[str, str]:
        return {path: mode for path, mode, _size, _digest in self.files}

    @property
    def input_digests(self) -> dict[str, str]:
        return {line.split("\t")[1]: line.split("\t")[4] for line in self.inputs}

def parse_manifest(path: pathlib.Path, expected_release: str | None = None) -> Manifest:
    require_regular(path, "deploy manifest")
    schema = release = policy = source = 0
    release_id = source_commit = source_state = ""
    inputs: list[str] = []
    input_names: set[str] = set()
    dirs: list[tuple[str, str]] = []
    files: list[tuple[str, str, int, str]] = []
    packed: list[tuple[str, str, int, str]] = []  # Inside bird.sqfs (docs/BIRD_PACK.md).
    paths: set[str] = set()
    artifacts: dict[str, tuple[str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        kind = fields[0] if fields else ""
        if kind == "schema" and len(fields) == 2 and fields[1] == MANIFEST_SCHEMA:
            schema += 1
        elif kind == "release" and len(fields) == 2:
            release += 1
            release_id = fields[1]
        elif kind == "target-mode-policy" and fields == ["target-mode-policy", "fat-capability"]:
            policy += 1
        elif kind == "source-commit" and len(fields) == 3:
            source += 1
            source_commit, source_state = fields[1], fields[2]
        elif kind == "artifact" and len(fields) == 4:
            name, artifact_path, digest = fields[1:]
            if name not in {"device-contract", "catalog"} or name in artifacts:
                fail("deploy manifest has invalid artifact records")
            safe_relative(artifact_path)
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                fail("deploy manifest has an invalid artifact digest")
            artifacts[name] = (artifact_path, digest)
        elif kind == "input" and len(fields) == 6:
            name = safe_relative(fields[1])
            if name in input_names or not re.fullmatch(r"[0-7]{3}", fields[2]):
                fail("deploy manifest has invalid input records")
            if not fields[3].isdigit() or not re.fullmatch(r"[0-9a-f]{64}", fields[4]) or not fields[5]:
                fail("deploy manifest has invalid input records")
            input_names.add(name)
            inputs.append(line)
        elif kind == "dir" and len(fields) == 3:
            relative = safe_relative(fields[1])
            if relative in paths or not re.fullmatch(r"[0-7]{3}", fields[2]):
                fail("deploy manifest has invalid directory records")
            paths.add(relative)
            dirs.append((relative, fields[2]))
        elif kind in ("file", "packed") and len(fields) == 5:
            relative = safe_relative(fields[1])
            if relative in paths or not re.fullmatch(r"[0-7]{3}", fields[2]):
                fail("deploy manifest has invalid file records")
            if not fields[3].isdigit() or not re.fullmatch(r"[0-9a-f]{64}", fields[4]):
                fail("deploy manifest has invalid file records")
            paths.add(relative)
            (files if kind == "file" else packed).append((relative, fields[2], int(fields[3]), fields[4]))
        else:
            fail(f"deploy manifest is malformed at record: {line!r}")
    if (schema, release, policy, source) != (1, 1, 1, 1):
        fail("deploy manifest has duplicate or missing authority records")
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        fail("deploy manifest source commit is not a full lowercase object ID")
    if source_state != "clean" and not re.fullmatch(r"dirty:[0-9a-f]{64}", source_state):
        fail("deploy manifest source state is invalid")
    if expected_release is not None and release_id != expected_release:
        fail(f"deploy manifest release mismatch: expected {expected_release}, got {release_id}")
    valid_input_sets = (EXPECTED_INPUTS,) + tuple(
        EXPECTED_INPUTS | {name} for name in OPTIONAL_SOURCE_KERNEL_INPUTS
    )
    if input_names not in valid_input_sets or len(inputs) != len(input_names):
        fail("deploy manifest external-input set changed")
    if set(artifacts) != {"device-contract", "catalog"}:
        fail("deploy manifest artifact set changed")
    if artifacts["device-contract"][0] != "bird/bird-device-contract.tsv":
        fail("deploy manifest device-contract path changed")
    if artifacts["catalog"][0] != "launcher/catalog.generated.h":
        fail("deploy manifest catalog path changed")
    named = {row[0] for row in files}
    if bool(packed) != ("bird.sqfs" in named) or bool(packed) != ("launcher-base.xrgb" in named):
        fail("deploy manifest mixes bird/ and its pack")
    if packed and any(not name.startswith("bird/") for name, *_ in packed) or \
            packed and any(name.startswith("bird/") for name in named):
        fail("deploy manifest mixes bird/ and its pack")
    return Manifest(release_id, source_commit, source_state, inputs, dirs, files, artifacts, packed)

def effective_mode_ok(path: pathlib.Path, intended: str, synthetic: bool) -> bool:
    if synthetic:
        owner = int(intended[0])
        if not os.access(path, os.R_OK):
            return False
        if owner & 2 and not os.access(path, os.W_OK):
            return False
        if owner & 1 and not os.access(path, os.X_OK):
            return False
        return True
    return stat.S_IMODE(path.stat().st_mode) == int(intended, 8)

def verify_release(
    root: pathlib.Path,
    release_id: str,
    synthetic_modes: bool,
    *,
    require_complete: bool = True,
) -> Manifest:
    require_directory(root, f"release {release_id}")
    manifest_path = root / "deploy-manifest.tsv"
    complete_path = root / ".complete"
    require_regular(manifest_path, "release manifest")
    if require_complete:
        require_regular(complete_path, "release completion marker")
        marker = complete_path.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", marker) or sha256_file(manifest_path) != marker:
            fail(f"release is incomplete or its completion marker changed: {release_id}")
    elif complete_path.exists() or complete_path.is_symlink():
        fail(f"precommit release unexpectedly has a completion marker: {release_id}")
    manifest = parse_manifest(manifest_path, release_id)
    expected_files: set[str] = set()
    for relative, mode, size, digest in manifest.files:
        target = root / relative
        require_regular(target, f"release file {release_id}/{relative}")
        if target.stat().st_size != size or sha256_file(target) != digest:
            fail(f"release file changed: {release_id}/{relative}")
        if not effective_mode_ok(target, mode, synthetic_modes):
            fail(f"release file mode contract failed: {release_id}/{relative}")
        expected_files.add(relative)
    for relative, mode in manifest.dirs:
        target = root / relative
        require_directory(target, f"release directory {release_id}/{relative}")
        if not effective_mode_ok(target, mode, synthetic_modes):
            fail(f"release directory mode contract failed: {release_id}/{relative}")
    actual_files: set[str] = set()
    for target in root.rglob("*"):
        relative = target.relative_to(root).as_posix()
        info = target.lstat()
        if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            fail(f"release contains a symlink or special node: {release_id}/{relative}")
        if stat.S_ISREG(info.st_mode) and relative not in {"deploy-manifest.tsv", ".complete"}:
            actual_files.add(relative)
    if actual_files != expected_files:
        missing = sorted(expected_files - actual_files)
        extra = sorted(actual_files - expected_files)
        fail(f"release file inventory differs from manifest: missing={missing} extra={extra}")
    actual_empty = {
        target.relative_to(root).as_posix()
        for target in root.rglob("*")
        if target.is_dir() and not any(target.iterdir())
    }
    expected_empty = {relative for relative, _mode in manifest.dirs}
    if actual_empty != expected_empty:
        fail(f"release empty-directory inventory differs from manifest: {release_id}")
    contract = {path: digest for path, _mode, _size, digest in manifest.packed}.get("bird/bird-device-contract.tsv")
    if (contract or sha256_file(root / "bird/bird-device-contract.tsv")) != manifest.artifacts["device-contract"][1]:
        fail(f"release device-contract artifact binding changed: {release_id}")
    return manifest

def parse_selector(data: bytes) -> str | None:
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        fail("selector is not ASCII")
    matches = re.findall(r"(?<!\S)bird_release=([A-Za-z0-9._-]+)(?=\s|$)", text)
    if not matches:
        return None
    if len(matches) != 1:
        fail("selector does not contain exactly one Bird release ID")
    return matches[0]

def verify_selector_for_release(data: bytes, release_id: str) -> None:
    if parse_selector(data) != release_id:
        fail(f"selector does not name release exactly: {release_id}")
    text = data.decode("ascii")
    required = (
        f"LINUX /bird-releases/{release_id}/KERNEL",
        f"INITRD /bird-releases/{release_id}/bird-initramfs.cpio.gz",
        f"FDT /bird-releases/{release_id}/dtb.img",
    )
    if any(text.count(value) != 1 for value in required):
        fail(f"selector paths do not name release exactly: {release_id}")

def extract_newc_member(compressed: pathlib.Path, requested: str) -> bytes:
    data = gzip.decompress(compressed.read_bytes())
    offset = 0
    while offset + 110 <= len(data):
        header = data[offset : offset + 110]
        if header[:6] != b"070701":
            fail("generated initramfs is not normalized newc")
        namesize = int(header[94:102], 16)
        filesize = int(header[54:62], 16)
        offset += 110
        name = data[offset : offset + namesize - 1].decode("utf-8", "surrogateescape")
        offset = (offset + namesize + 3) & ~3
        payload = data[offset : offset + filesize]
        offset = (offset + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        if name.lstrip("./") == requested.lstrip("/"):
            return payload
    fail(f"generated initramfs member is missing: {requested}")

