#!/usr/bin/env python3
"""Prepare, publish, inspect or roll back birdOS namespace v1 on one card."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import os
import pathlib
import re
import stat
import subprocess
import time
from collections.abc import Iterator


REVISION = "bird-canonical-namespace-v1"
COMMITTED = [f"revision\t{REVISION}", "state\tcommitted"]
ROLLBACK_STATE = re.compile(r"rolling-back-([1-9][0-9]{0,18})-([0-9a-f]{64})")
STATE_FILES = ("favorites.txt", "recent.txt")
FRESH_DIRS = ("apps", "boot-state", "home", "log", "migrations", "recovery", "state")


def fail(message: str) -> None:
    raise SystemExit(f"error: {message}")


def fsync_dir(path: pathlib.Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def reject_link(path: pathlib.Path, label: str, *, missing_ok: bool = False) -> None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        if missing_ok:
            return
        fail(f"{label} missing: {path}")
    if stat.S_ISLNK(mode):
        fail(f"{label} must not be a symlink: {path}")
    if not stat.S_ISDIR(mode):
        fail(f"{label} must be a directory: {path}")


def disk_field(path: pathlib.Path, key: str, fixture: pathlib.Path | None) -> str:
    if fixture:
        for line in fixture.read_text(encoding="utf-8").splitlines():
            fields = line.split("\t")
            if len(fields) == 3 and fields[0] == str(path) and fields[1] == key:
                return fields[2]
        return ""
    output = subprocess.check_output(("diskutil", "info", str(path)), text=True)
    for line in output.splitlines():
        left, separator, right = line.partition(":")
        if separator and left.strip() == key:
            return right.strip()
    return ""


def validate_card(bird: pathlib.Path, data: pathlib.Path, fixture: pathlib.Path | None) -> str:
    reject_link(bird, "BIRD volume")
    reject_link(data, "BIRD-DATA volume")
    whole = disk_field(bird, "Part of Whole", fixture)
    if not whole:
        fail("cannot identify card parent")
    if disk_field(data, "Part of Whole", fixture) != whole:
        fail("volumes are on different disks")
    whole_path = pathlib.Path(f"/dev/{whole}")
    if not (disk_field(whole_path, "Device Location", fixture) == "External" or disk_field(whole_path, "Protocol", fixture) == "Secure Digital"):
        fail("refusing disk that is neither external nor a physical SD card")
    if disk_field(whole_path, "Removable Media", fixture) != "Removable":
        fail("refusing non-removable disk")
    if disk_field(bird, "Device Identifier", fixture) != f"{whole}s1":
        fail("BIRD is not p1")
    if disk_field(data, "Device Identifier", fixture) != f"{whole}s6":
        fail("data is not p6")
    if disk_field(bird, "Volume Read-Only", fixture) != "No" or disk_field(data, "Volume Read-Only", fixture) != "No":
        fail("card volume is read-only")
    return whole


class CardLock:
    """Interoperate with the shell updater's per-card fcntl transaction lock."""

    def __init__(self, whole: str) -> None:
        if not whole or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for character in whole):
            fail("unsafe whole-disk identity for card lock")
        self.root = pathlib.Path("/tmp/bird-card-locks")
        self.root.mkdir(mode=0o700, exist_ok=True)
        root_stat = self.root.lstat()
        if not stat.S_ISDIR(root_stat.st_mode) or stat.S_ISLNK(root_stat.st_mode):
            fail("Bird card lock directory is unsafe")
        if root_stat.st_uid != os.getuid() or stat.S_IMODE(root_stat.st_mode) != 0o700:
            fail("Bird card lock directory authority is unsafe")
        self.transaction_path = self.root / f"{whole}.transaction"
        self.serial_path = self.root / f"{whole}.serial"
        self.owner_path = self.root / f"{whole}.lock"
        self.transaction_fd = -1
        self.serial_fd = -1
        self.token = f"{os.getpid()}:{int(time.time_ns())}:{int(time.time())}"

    def _open_mutex(self, path: pathlib.Path) -> int:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) != 0o600 or metadata.st_nlink != 1:
            os.close(fd)
            fail(f"Bird card mutex is unsafe: {path}")
        return fd

    @staticmethod
    def _lock(fd: int, message: str) -> None:
        deadline = time.monotonic() + 15.0
        while True:
            try:
                fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    fail(message)
                time.sleep(0.025)

    def __enter__(self) -> CardLock:
        self.transaction_fd = self._open_mutex(self.transaction_path)
        self._lock(self.transaction_fd, "another Bird card transaction is active")
        self.serial_fd = self._open_mutex(self.serial_path)
        self._lock(self.serial_fd, "Bird card lock recovery is busy")
        try:
            if self.owner_path.exists() and not self.owner_path.is_symlink():
                fail("Bird card lock is not an atomic owner symlink")
            if self.owner_path.is_symlink():
                self.owner_path.unlink()
            self.owner_path.symlink_to(self.token)
            if os.readlink(self.owner_path) != self.token:
                fail("atomic Bird card lock verification failed")
        finally:
            fcntl.lockf(self.serial_fd, fcntl.LOCK_UN)
            os.close(self.serial_fd)
            self.serial_fd = -1
        return self

    def __exit__(self, _type: object, _value: object, _traceback: object) -> None:
        if self.serial_fd < 0:
            self.serial_fd = self._open_mutex(self.serial_path)
            self._lock(self.serial_fd, "Bird card lock release is busy")
        try:
            if self.owner_path.is_symlink() and os.readlink(self.owner_path) == self.token:
                self.owner_path.unlink()
        finally:
            fcntl.lockf(self.serial_fd, fcntl.LOCK_UN)
            os.close(self.serial_fd)
            self.serial_fd = -1
            if self.transaction_fd >= 0:
                fcntl.lockf(self.transaction_fd, fcntl.LOCK_UN)
                os.close(self.transaction_fd)
                self.transaction_fd = -1


def hash_file(path: pathlib.Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def copy_file_bytes(source: pathlib.Path, destination: pathlib.Path) -> None:
    with source.open("rb") as input_stream, destination.open("xb") as output_stream:
        for block in iter(lambda: input_stream.read(1024 * 1024), b""):
            output_stream.write(block)
        output_stream.flush()
        os.fsync(output_stream.fileno())


def tree_entries(source: pathlib.Path, relative: pathlib.Path, *,
                 legacy_bios: bool = False) -> Iterator[tuple[pathlib.Path, pathlib.Path, bool]]:
    """Walk strictly: rglob can silently omit unreadable directories."""

    for entry in sorted(os.scandir(source), key=lambda item: os.fsencode(item.name)):
        if legacy_bios and (entry.name == ".DS_Store" or entry.name.startswith("._")):
            continue
        path = pathlib.Path(entry.path)
        name = relative / entry.name
        if entry.is_symlink():
            fail(f"symlink rejected in migration tree: {path}")
        directory = entry.is_dir(follow_symlinks=False)
        if not directory and not entry.is_file(follow_symlinks=False):
            fail(f"unsupported migration entry: {path}")
        yield path, name, directory
        if directory:
            yield from tree_entries(path, name, legacy_bios=legacy_bios)


def purge_macos_metadata(root: pathlib.Path) -> None:
    """Remove host-only exFAT sidecars created while publishing new bytes."""

    for path in sorted(root.rglob("*"), reverse=True):
        if path.name == ".DS_Store" or path.name.startswith("._"):
            if not path.is_file() or path.is_symlink():
                fail(f"unsafe macOS metadata sidecar: {path}")
            path.unlink()


def payload_inventory(bird: pathlib.Path, bios: pathlib.Path) -> list[str]:
    result: list[str] = []
    for name, root in (("Bird", bird), ("bios", bios)):
        mode = root.lstat().st_mode
        if not stat.S_ISDIR(mode) or stat.S_ISLNK(mode):
            fail(f"prepared {name} root is not a real directory")
        result.append(f"d\t{stat.S_IMODE(mode):04o}\t0\t-\t{name}")
        for path, relative, directory in tree_entries(root, pathlib.Path(name)):
            info = path.lstat()
            permissions = stat.S_IMODE(info.st_mode)
            if directory and stat.S_ISDIR(info.st_mode):
                result.append(f"d\t{permissions:04o}\t0\t-\t{relative.as_posix()}")
            elif not directory and stat.S_ISREG(info.st_mode):
                result.append(f"f\t{permissions:04o}\t{info.st_size}\t{hash_file(path)}\t{relative.as_posix()}")
            else:
                fail(f"entry changed while reading migration tree: {path}")
    return sorted(result, key=lambda line: line.split("\t", 4)[4].encode())


def record_bytes(lines: list[str]) -> bytes:
    return ("\n".join(lines) + "\n").encode("utf-8")


def write_record(path: pathlib.Path, lines: list[str], *, stage: pathlib.Path | None = None) -> None:
    # A lost rename must not leave an unsealed scratch file inside Bird.
    temporary = (stage or path.parent) / f"{path.name}.new-{os.getpid()}-{time.time_ns()}"
    with temporary.open("xb") as stream:
        stream.write(record_bytes(lines))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    fsync_dir(path.parent)
    if temporary.parent != path.parent:
        fsync_dir(temporary.parent)


def read_record(path: pathlib.Path) -> bytes | None:
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            fail(f"not a regular migration record: {path}")
        return path.read_bytes()
    except FileNotFoundError:
        return None


class Migration:
    def __init__(self, data: pathlib.Path) -> None:
        self.data = data
        self.control = data / ".bird-namespace-v1"
        self.prepare = self.control / "prepare"
        self.inventory_path = self.control / "inventory.tsv"
        self.state_path = self.control / "state.tsv"
        self.canonical_bird = data / "Bird"
        self.marker = self.canonical_bird / "namespace-v1.tsv"
        self.canonical_bios = data / "ROMS" / "bios"
        self.legacy_bird = data / "MUOS" / "Bird"
        self.legacy_bios = data / "MUOS" / "bios"
        self.legacy_state = data / ".config" / "bird"

    def validate_roots(self) -> None:
        reject_link(self.data / "MUOS", "legacy MUOS root")
        reject_link(self.data / "ROMS", "canonical ROM root")
        reject_link(self.legacy_bios, "legacy BIOS root")
        reject_link(self.legacy_bird, "legacy Bird fallback", missing_ok=True)
        reject_link(self.legacy_state.parent, "legacy configuration", missing_ok=True)
        reject_link(self.legacy_state, "legacy persistence", missing_ok=True)
        reject_link(self.control, "migration control", missing_ok=True)
        reject_link(self.prepare, "prepared payload", missing_ok=True)
        reject_link(self.canonical_bird, "canonical Bird state", missing_ok=True)
        reject_link(self.canonical_bios, "canonical BIOS root", missing_ok=True)
        if self.legacy_bios.stat().st_dev != self.data.stat().st_dev:
            fail("legacy BIOS is not on p6")

    def state(self) -> str:
        raw = read_record(self.state_path)
        if raw is None:
            return "none"
        prefix = f"revision\t{REVISION}\nstate\t".encode("ascii")
        if raw.startswith(prefix) and raw.endswith(b"\n") and raw.isascii():
            value = raw[len(prefix):-1].decode("ascii")
            if value in ("prepared", "committed", "rolled-back") or ROLLBACK_STATE.fullmatch(value):
                return value
        fail("invalid namespace transaction state")

    def set_state(self, value: str) -> None:
        write_record(self.state_path, [f"revision\t{REVISION}", f"state\t{value}"])

    def live_entries(self) -> Iterator[tuple[pathlib.Path, pathlib.Path, bool]]:
        for name in STATE_FILES:
            source = self.legacy_state / name
            try:
                mode = source.lstat().st_mode
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(mode):
                fail(f"not a regular legacy persistence file: {source}")
            yield source, pathlib.Path("Bird/state") / name, False
        yield from tree_entries(self.legacy_bios, pathlib.Path("bios"), legacy_bios=True)

    def verify_sources(self, payload: list[str]) -> None:
        # The copy deliberately strips host metadata. Compare names, types
        # and content, not legacy permissions or unrelated MUOS history.
        current = {"Bird": "-", "bios": "-", **{f"Bird/{name}": "-" for name in FRESH_DIRS}}
        for source, name, directory in self.live_entries():
            current[name.as_posix()] = "-" if directory else hash_file(source)
        expected = {name: digest for _, _, _, digest, name in (line.split("\t", 4) for line in payload)}
        if current != expected:
            fail("legacy persistence or BIOS changed; preserve both copies and reconcile before commit")

    def verify_prepared(self) -> set[str]:
        # Publish Bird, then bios. After rmdir only the sealed canonical
        # trees and possibly the exact activation record may be present.
        staged = {path.name for path in self.prepare.iterdir()} if self.prepare.exists() else set()
        if staged not in ({"Bird", "bios"}, {"bios"}, set()):
            fail("unexpected prepared namespace layout")
        if "Bird" in staged and self.canonical_bird.exists():
            fail("mixed state: both prepared and canonical Bird trees exist")
        if "bios" in staged and self.canonical_bios.exists() and any(self.canonical_bios.iterdir()):
            fail("mixed state: both prepared and canonical BIOS trees exist")
        bird = self.prepare / "Bird" if "Bird" in staged else self.canonical_bird
        bios = self.prepare / "bios" if "bios" in staged else self.canonical_bios
        if not bird.is_dir() or not bios.is_dir():
            fail("missing prepared or canonical tree")
        payload = payload_inventory(bird, bios)
        marker = read_record(self.marker) if not self.prepare.exists() else None
        if marker is not None:
            if marker != record_bytes(COMMITTED):
                fail("unexpected canonical namespace marker")
            payload = [line for line in payload if line.split("\t", 4)[4] != "Bird/namespace-v1.tsv"]
        if read_record(self.inventory_path) != record_bytes([f"revision\t{REVISION}", *payload]):
            fail("prepared payload differs from its sealed inventory")
        self.verify_sources(payload)
        return staged

    def verify_committed(self) -> None:
        # Canonical content may legitimately have changed since activation.
        if (self.prepare.exists() or not self.canonical_bios.is_dir()
                or read_record(self.marker) != record_bytes(COMMITTED)):
            fail("committed marker disagrees with canonical trees")

    def prepare_payload(self) -> None:
        self.validate_roots()
        state = self.state()
        if ROLLBACK_STATE.fullmatch(state):
            fail("rollback in progress; retry rollback")
        if state == "committed":
            self.verify_committed()
            print("Canonical namespace is already committed.")
            return
        if self.canonical_bird.exists():
            fail("mixed state: canonical Bird tree exists without committed transaction")
        if self.canonical_bios.exists() and any(self.canonical_bios.iterdir()):
            fail("mixed state: canonical BIOS tree is not empty")
        self.control.mkdir(mode=0o700, exist_ok=True)
        if self.prepare.exists():
            self.verify_prepared()
            self.set_state("prepared")
            print("Canonical namespace is already prepared and verified.")
            return
        if state == "prepared":
            fail("prepared transaction is missing its staged data")
        previous = read_record(self.inventory_path)
        if previous is not None and not previous.startswith(record_bytes([f"revision\t{REVISION}"])):
            fail("unrecognized namespace inventory")
        temporary = self.control / f"prepare-new-{os.getpid()}-{time.time_ns()}"
        temporary.mkdir()
        bird = temporary / "Bird"
        bios = temporary / "bios"
        for directory in FRESH_DIRS:
            (bird / directory).mkdir(parents=True)
        # Only file bytes are part of the fixed BIOS authority. copy2() asks
        # macOS to preserve xattrs on exFAT, which materializes one AppleDouble
        # `._` sidecar per file and can nearly double the tree. Do not copy
        # host metadata into the device's canonical content namespace.
        bios.mkdir()
        for source, name, directory in self.live_entries():
            if directory:
                (temporary / name).mkdir()
            else:
                copy_file_bytes(source, temporary / name)
        purge_macos_metadata(temporary)
        payload = payload_inventory(bird, bios)
        bios_file_count = sum(line.startswith("f\t") and line.split("\t", 4)[4].startswith("bios/") for line in payload)
        self.verify_sources(payload)
        # Seal first so a failed inventory write cannot strand prepare/.
        # A retry may reuse an exact orphan seal, never overwrite a mystery.
        seal = [f"revision\t{REVISION}", *payload]
        if previous is None or state == "rolled-back":
            write_record(self.inventory_path, seal)
        elif previous != record_bytes(seal):
            fail("orphan namespace inventory differs from verified data")
        os.replace(temporary, self.prepare)
        fsync_dir(self.control)
        self.set_state("prepared")
        print(f"Prepared and verified {bios_file_count} BIOS files.")

    def commit(self) -> None:
        self.validate_roots()
        state = self.state()
        if ROLLBACK_STATE.fullmatch(state):
            fail("rollback in progress; retry rollback")
        if state == "committed":
            self.verify_committed()
            fsync_dir(self.control)
            print("Canonical namespace is already committed.")
            return
        if state != "prepared":
            fail("no verified prepared transaction")
        staged = self.verify_prepared()
        if "Bird" in staged:
            os.replace(self.prepare / "Bird", self.canonical_bird)
        fsync_dir(self.data)
        if "bios" in staged:
            if self.canonical_bios.exists():
                self.canonical_bios.rmdir()  # only an empty placeholder
            os.replace(self.prepare / "bios", self.canonical_bios)
        fsync_dir(self.canonical_bios.parent)
        if self.prepare.exists():
            self.prepare.rmdir()
        fsync_dir(self.control)
        if staged:
            self.verify_prepared()  # recheck moved copies and live inputs before activation
        marker = read_record(self.marker)
        if marker is None:
            write_record(self.marker, COMMITTED, stage=self.control)
        elif marker == record_bytes(COMMITTED):
            fsync_dir(self.canonical_bird)
        else:
            fail("unexpected canonical namespace marker")
        self.set_state("committed")
        print("Canonical namespace committed; legacy fallback data retained.")

    def verify_rollback(self, archive: pathlib.Path, digest: str) -> set[str]:
        # No lookup by newest timestamp. There must be exactly one copy of
        # each tree, in a layout reachable by the ordered renames below.
        reject_link(archive, "rollback transaction")
        moved = {path.name for path in archive.iterdir()} - {"inventory.tsv"}
        if self.prepare.exists() or moved not in (set(), {"Bird"}, {"Bird", "bios"}):
            fail("unexpected rollback archive layout")
        if ("Bird" in moved) == self.canonical_bird.exists() or ("bios" in moved) == self.canonical_bios.exists():
            fail("ambiguous or missing rollback tree")
        bird = archive / "Bird" if "Bird" in moved else self.canonical_bird
        bios = archive / "bios" if "bios" in moved else self.canonical_bios
        reject_link(bird, "rollback Bird tree")
        reject_link(bios, "rollback BIOS tree")
        if read_record(bird / self.marker.name) != record_bytes(COMMITTED):
            fail("invalid rollback namespace marker")
        seal = read_record(archive / "inventory.tsv")
        if seal is None or hashlib.sha256(seal).hexdigest() != digest:
            fail("rollback inventory disagrees with transaction")
        if seal != record_bytes([f"revision\t{REVISION}", *payload_inventory(bird, bios)]):
            fail("rollback data changed; preserve both trees and reconcile")
        return moved

    def rollback(self) -> None:
        self.validate_roots()
        state = self.state()
        parent = self.control / "rollback"
        reject_link(parent, "rollback archive", missing_ok=True)
        if state == "committed":
            # Old interrupted transactions have no intent. Never infer one
            # from leftover archives when either active tree is missing.
            self.verify_committed()
            timestamp = int(time.time())
            if not 0 < timestamp < 10**19:
                fail("invalid rollback timestamp")
            archive = parent / str(timestamp)
            if archive.exists() or archive.is_symlink():
                fail("rollback timestamp occupied; retry after the clock advances")
            seal = [f"revision\t{REVISION}", *payload_inventory(self.canonical_bird, self.canonical_bios)]
            archive.mkdir(parents=True)
            write_record(archive / "inventory.tsv", seal)
            fsync_dir(parent)
            digest = hashlib.sha256(record_bytes(seal)).hexdigest()
            if self.state() != state:
                fail("namespace state changed during rollback preparation")
            state = f"rolling-back-{archive.name}-{digest}"
            self.set_state(state)

        intent = ROLLBACK_STATE.fullmatch(state)
        if not intent:
            fail("canonical namespace is not committed")
        stamp, digest = intent.groups()
        archive = parent / stamp
        moved = self.verify_rollback(archive, digest)
        fsync_dir(self.control)  # also retry an interrupted intent flush
        for name, source in (("Bird", self.canonical_bird), ("bios", self.canonical_bios)):
            if name not in moved:
                if self.state() != state:
                    fail("rollback intent changed")
                if os.path.lexists(archive / name):
                    fail("rollback destination appeared during the transaction")
                os.replace(source, archive / name)
            fsync_dir(archive)
            fsync_dir(source.parent)
        if self.verify_rollback(archive, digest) != {"Bird", "bios"}:
            fail("rollback archive incomplete")
        if self.state() != state:
            fail("rollback intent changed")
        self.set_state("rolled-back")
        print(f"Canonical trees retained at {archive}; legacy fallback is unchanged.")

    def status(self) -> None:
        self.validate_roots()
        state_value = self.state()
        partial = state_value == "prepared" and self.canonical_bird.exists()
        print(f"revision\t{REVISION}")
        print(f"state\t{state_value}")
        print(f"prepared\t{int(self.prepare.exists())}")
        print(f"partial-commit\t{int(partial)}")
        print(f"canonical-bird\t{int(self.canonical_bird.is_dir())}")
        print(f"canonical-bios\t{int(self.canonical_bios.is_dir() and any(self.canonical_bios.iterdir()))}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "commit", "status", "rollback"))
    parser.add_argument("--bird", type=pathlib.Path, default=pathlib.Path("/Volumes/BIRD"))
    parser.add_argument("--data", type=pathlib.Path, default=pathlib.Path("/Volumes/BIRD-DATA"))
    parser.add_argument("--device-info", type=pathlib.Path)
    args = parser.parse_args()
    if args.device_info:
        roots = (str(args.bird), str(args.data), str(args.device_info))
        if not all(value.startswith(("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")) for value in roots):
            fail("device metadata override is limited to temporary host fixtures")
    whole = validate_card(args.bird, args.data, args.device_info)
    with CardLock(whole):
        migration = Migration(args.data)
        getattr(migration, "prepare_payload" if args.action == "prepare" else args.action)()


if __name__ == "__main__":
    main()
