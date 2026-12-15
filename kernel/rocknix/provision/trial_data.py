"""Private layout A trial only. Never copy, restore or rewrite mutable state."""
import hashlib
import os
from pathlib import Path
import stat

import offline


def approval(meta):
    """Review pin for ONE already verified signed edge, not a trust source.

    A reviewer must establish both directions for every writer, including
    newly enabled providers and overrides. State epoch 1 is necessary but
    does not establish e.g. emulator serialization or database compatibility.
    """
    contract = meta["contract"]
    offline.require(contract["layout"] == "bird-layout-v1-A" and
                    all(type(contract[key]) is int and contract[key] == 1
                        for key in ("state", "packs")), "incompatible trial data epoch")
    policy = {"schema": "bird-trial-writers-v1", "storage": "shared",
              "saves": "bird-saves-v1", "read_write": "bidirectional",
              "incompatible_migration": "after-retirement"}
    return hashlib.sha256(offline.encode({"policy": policy, "transition": meta})).hexdigest()


def check(data, meta):
    """Check the common writer namespace; compare the result to an independent pin.

    Preflight and trial only, never a gate on returning to the known base.
    No recursion into content and no assumption that unchanged user bytes
    are a sign of success. The mounted profile needs a separate health check.
    """
    pin = approval(meta)
    volume = data.lstat().st_dev
    for path, names in (
        (data, ("Bird", "ROMS", "MEDIA", "Saves", "States")),
        (data/"Bird", ("layout", "namespace-v1.tsv", "runtime", "state")),
        (data/"Bird/state", ("save-profile",)),
        (data/"Bird/runtime", ("storage.ext4",)),
        (data/"ROMS", ()), (data/"MEDIA", ()), (data/"Saves", ()), (data/"States", ()),
    ):
        info = path.lstat()
        offline.require(stat.S_ISDIR(info.st_mode) and info.st_dev == volume and
                        os.access(path, os.R_OK | os.W_OK | os.X_OK), "trial data directory unavailable")
        if names:
            offline.exact_names(path, *names)

    for name, value in (
        ("Bird/layout", b"bird-layout-v1-A\n"),
        ("Bird/namespace-v1.tsv", b"revision\tbird-canonical-namespace-v1\nstate\tcommitted\n"),
        ("Bird/state/save-profile", b"bird-saves-v1\n"),
    ):
        marker = offline.regular(data/name)
        info = marker.stat()
        offline.require(info.st_dev == volume and info.st_size == len(value)
                        and marker.read_bytes() == value, "incompatible trial data marker")

    storage = offline.regular(data/offline.STORAGE)
    with storage.open("rb") as stream:
        info = os.fstat(stream.fileno())
        stream.seek(1080)
        offline.require(info.st_dev == volume and info.st_size == 256 << 20
                        and stream.read(2) == b"\x53\xef" and os.access(storage, os.W_OK),
                        "trial STORAGE unavailable")
    return pin


def _mount(root, kind, mounts):
    # Fixed guest paths have no mountinfo escape characters. Reject missing,
    # stacked, subdirectory, read-only and noncanonical mounts.
    info = root.lstat()
    device = f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}"
    found = [row for row in mounts if len(row) >= 10 and row[4] == str(root)]
    offline.require(len(found) == 1 and stat.S_ISDIR(info.st_mode) and root.resolve() == root,
                    f"expected single {kind} mount")
    row, = found
    offline.require(row[2:4] == [device, "/"] and row[-4:-2] == ["-", kind] and
                    all("rw" in value.split(",") for value in (row[5], row[-1])),
                    f"unexpected {kind} mount")
    return device


def check_mounted(storage, *, data=Path("/run/bird-data")):
    """Check the trial's actual Linux mounts at the application health gate.

    The seed UUID is shared by cards. File identity of the backing image,
    not a UUID, folder name or health marker alone, binds the loop to DATA.
    """
    mounts = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()]
    _mount(data, "exfat", mounts)
    device = _mount(storage, "ext4", mounts)
    loop = Path("/sys/dev/block")/device/"loop"
    source = Path((loop/"backing_file").read_text().removesuffix("\n"))
    image = offline.regular(data/offline.STORAGE)
    offline.require(source.is_absolute() and source.samefile(image)
                    and image.stat().st_dev == data.stat().st_dev and image.stat().st_size == 256 << 20
                    and (loop/"offset").read_text().strip() == "0", "unexpected STORAGE backing")
    _profile_health(storage)


def _profile_health(storage):
    volume = storage.stat().st_dev
    for name in (".config", ".config/system", ".config/system/configs", ".config/retroarch"):
        path = storage/name
        info = path.lstat()
        offline.require(stat.S_ISDIR(info.st_mode) and info.st_dev == volume and
                        os.access(path, os.R_OK | os.W_OK | os.X_OK), "trial profile unavailable")
    for name in (".bird-storage", ".configured", ".config/system/configs/system.cfg",
                 ".config/retroarch/retroarch.cfg", ".config/retroarch/retroarch-core-options.cfg"):
        path = offline.regular(storage/name)
        info = path.stat()
        offline.require(info.st_dev == volume and (name == ".configured" or info.st_size > 0)
                        and os.access(path, os.R_OK), "incomplete trial profile")
        if name == ".bird-storage":
            value = b"bird-storage-v1\n"
            offline.require(info.st_size == len(value) and path.read_bytes() == value,
                            "unknown STORAGE schema")
    space = os.statvfs(storage)
    offline.require(space.f_bavail > 0 and space.f_favail > 0, "STORAGE exhausted")
