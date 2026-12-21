#!/usr/bin/env python3
"""Signed update rehearsal for layout A. Only operates on offline directory pairs."""
import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from components import render_native, resolve, routes, SPLIT_SHA
from layout import STORAGE

CONTRACT = dict(schema="bird-offline-v1", model="anbernic,rg34xx-sp", soc="H700",
                layout="bird-layout-v1-A", state=1, packs=1, kernel="7.0.11",
                modules="7.0.11", key_epoch=1,
                bootloader="e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7")
SELECTOR = "extlinux/extlinux.conf"
SYSTEM = "ROCKNIX-SYSTEM"
SCRATCH = ".bird-write"
MARGIN = 4 << 20  # Also covers selector publication (<1 MiB).
PER_FILE = 128 << 10  # Allocation and directory allowance on removable media.
# Local trials only. The operator, not a bundle, selects the installed loader.
CONTROL = CONTRACT["bootloader"]
LOADERS = {
    CONTROL: 17_563_981,
    "7b7ddd64b450d6122ea498cefa932887b75fab73a80a3f52cb496a8f8290b582": 62 << 20,
    "c87e6cbd76cc3ce7e5abc0c02723b057912cd71cb7c80c19725c762f150d25a2": 62 << 20,
    "250f2996c801ab470a0b7c45c35d0f2ec8cbbfc83b908ee17d724af33afbb3cd": 62 << 20,
}
# One-build bundles also admit the loaders on our own units. The signed
# pairs never do. B and C's kernel limit is unmeasured, so keep the smallest.
SAFE_LOADER = "7b370b2a2bdb219bb90ab6a7870e94a90a6de09a2876b8361fdedc2999557a7a"
# A has the one-copy loader behind the SPL that keeps its RAM geometry.
CACHE_LOADER = "dd89f16c12128e3e2feed83271cbb4fdc02e8ca377c659ce3947ffb5ea0ea81e"
# The safe-mode loader that also starts LPDDR3 units, on trial on B (docs/LPDDR3.md).
STRAP_LOADER = "fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe"
BUILD_LOADERS = {**LOADERS, **dict.fromkeys((SAFE_LOADER, CACHE_LOADER, STRAP_LOADER), LOADERS[CONTROL])}
FULL_SHA = "5b3c58214717e545173cd00cc2e0d048a8a0b7bc949790a01d5296d3a48af83a"
PRESCAN = "658d99c83c42772b557366eb6deec34250d0a065d99822151c060f44038d050c"
SLAB = "d47d5a74235153449a94c18aeac5894cb87bcfec5ccb3bdc4e496e025dc480c3"
LIMIT_SLAB = "f598b1655e9bff24529f26978f08cbd2e018f050fb51c28bfe38ab5850e844f7"
HDMI_OFF = "e6458c1fc25cfeeeab3d496443df647b44fad8179175b5a198a5b6e1a49397a2"
BOARD_DTB = "f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31"
PAIRINGS = {(PRESCAN, HDMI_OFF, FULL_SHA), (PRESCAN, HDMI_OFF, SPLIT_SHA),
            (SLAB, BOARD_DTB, FULL_SHA)}
REQUIRED_INPUTS = set("""KERNEL dtb.img ROCKNIX-SYSTEM ROCKNIX-STORAGE usr/bin/autostart
initramfs/init rocknix-singleadc-joypad.ko initramfs/busybox PortMaster.zip PortMaster/pugwash
PortMaster/PortMaster.sh PortMaster/mod_ROCKNIX.txt PortMaster/funcs.txt PortMaster/harbourmaster""".split())
INPUT_SETS = (REQUIRED_INPUTS, REQUIRED_INPUTS | {"source-kernel-trim1-lz4.tsv"})
# What a build from tools/system names (card.py INPUT_PATHS). One-build only.
SOURCE_INPUTS = frozenset("""KERNEL dtb.img ROCKNIX-SYSTEM ROCKNIX-STORAGE bird/bird-autostart
initramfs/init initramfs/busybox linux/config linux/modules.builtin linux/rocknix-singleadc-joypad.c""".split())


def compatible(files, managed, loader, *, release=None, pinned=True):
    loaders = LOADERS if pinned else BUILD_LOADERS
    require(loader in loaders, "unsupported loader, check the reader maintenance procedure")
    size, kernel = files["KERNEL"]
    require(0 < size <= loaders[loader], "kernel exceeds installed loader limit")
    pairing = kernel, files["dtb.img"][1], managed[SYSTEM][1]
    if not pinned:
        pass  # A signed build description, not a lab triple, vouches for these bytes.
    elif kernel == LIMIT_SLAB or release == "v6.23-size":
        require(CONTRACT.get("boundary_trial") is True and release == "v6.23-size"
                and size == 62 << 20 and pairing == (LIMIT_SLAB, BOARD_DTB, FULL_SHA),
                "diagnostic kernel requires explicit boundary trial")
    else:
        require(pairing in PAIRINGS,
                "unverified kernel, DTB or SYSTEM for this loader, use a matched OS build")
    # Even the smallest map leaves more space above ramdisk_addr_r
    # than the entire boot volume. Account separately for live FAT space.
    require(0 < files["bird-initramfs.cpio.gz"][0] <= 128 << 20,
            "invalid initramfs length")
    require(0 < files[SELECTOR][0] < 0x100000, "selector exceeds PXE window")


def bundle_entries(bundle, signed):
    names = {"boot", "runtime"}
    if signed:
        names.update(("update.json", "update.sig"))
    require({p.name for p in bundle.iterdir()} == names, "unexpected bundle member")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def regular(path):
    require(path.is_file() and not path.is_symlink(), f"expected regular file {path}")
    return path


def record(path):
    h = hashlib.sha256()
    with regular(path).open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return [path.stat().st_size, h.hexdigest()]


def owned_directories(files):
    directories = {parent.as_posix() for k in files for parent in Path(k).parents}
    if "components.json" in files:
        directories.add("packs")  # The builder also creates this for an empty selection.
    return directories


def inventory_paths(root, *, managed=None, interrupted=False):
    require(root.is_dir() and not root.is_symlink(), "missing component tree")
    folded = set()
    allowed = owned_directories(managed) if managed is not None else None
    # Unlike glob, propagate directory read errors. Never retire or publish
    # an unknown directory, even when it contains no files to hash.
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                p = Path(entry.path)
                name = p.relative_to(root).as_posix()
                require(not entry.is_symlink() and re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
                        and not p.name.endswith(".") and name.lower() not in folded, "unsafe path")
                folded.add(name.lower())
                if entry.is_dir():
                    require(allowed is None or name in allowed, "unexpected installed directory")
                    pending.append(p)
                elif interrupted and name == SCRATCH:
                    regular(p)  # Always discarded, never reusable payload.
                else:
                    yield name, p


def inventory(root, *, managed=None, interrupted=False):
    entries = inventory_paths(root, managed=managed, interrupted=interrupted)
    return {name: record(path) for name, path in entries}


def release_id(value):
    require(isinstance(value, str) and re.fullmatch(r"v[0-9][a-zA-Z0-9_.-]{0,62}", value) and ".." not in value
            and not value.endswith("."),
            "bad release ID")
    return value


def selected(selector):
    text = regular(selector).read_text()
    ids = re.findall(r"\bbird_release=(\S+)", text)
    require(len(ids) == 1, "invalid selector")
    name = release_id(ids[0])
    for directive, file in (("LINUX", "KERNEL"), ("FDT", "dtb.img"), ("INITRD", "bird-initramfs.cpio.gz")):
        values = re.findall(rf"^\s*{directive}\s+(\S+)", text, re.M | re.I)
        require(values == [f"/bird-releases/{name}/{file}"], "split selector")
    return name


def validate(boot, runtime, *, slot=None, expected=None, pinned=True):
    files = inventory(boot, managed=expected["boot"] if expected is not None else None)
    managed = inventory(runtime, managed=expected["runtime"] if expected is not None else None)
    if expected is not None:
        # Don't interpret or decompress a download whose bytes aren't signed.
        require(files == expected["boot"] and managed == expected["runtime"], "altered bundle")
    release = selected(boot/SELECTOR)
    manifest = "deploy-manifest.tsv"
    require((boot/".complete").read_text().strip() == files[manifest][1], "damaged completion marker")
    rows = [line.split("\t") for line in (boot/manifest).read_text().splitlines()]
    require([r for r in rows if r[0] == "release"] == [["release", release]]
            and rows[0] == ["schema", "bird-deploy-v1"], "manifest release")
    expected = {}
    inputs = set()
    for r in rows:
        if r[0] == "input":
            require(len(r) == 6 and r[1] not in inputs and re.fullmatch("[0-7]{3}", r[2])
                    and re.fullmatch("[0-9]+", r[3]) and re.fullmatch("[0-9a-f]{64}", r[4])
                    and r[5], "invalid manifest input")
            inputs.add(r[1])
        if r[0] == "file":
            require(len(r) == 5 and r[1] not in expected, "duplicate payload")
            expected[r[1]] = [int(r[3]), r[4]]
    # The trial kernels use just one of post-flash.sh's optional authorities.
    require(inputs in INPUT_SETS or not pinned and inputs == SOURCE_INPUTS,
            "manifest inputs incompatible with boot hook")
    require({"KERNEL", "dtb.img", "bird-initramfs.cpio.gz", "post-flash.sh", "mount-storage.sh",
             "bird/bird-launcher", "bird/bird-device-contract.tsv", SELECTOR} <= expected.keys()
            and expected == {k:v for k,v in files.items() if k not in (manifest, ".complete")},
            "payload inventory mismatch")
    for name in files:
        require(name in {manifest, ".complete", "KERNEL", "dtb.img", "bird-initramfs.cpio.gz",
                         "post-flash.sh", "mount-storage.sh", "SYSTEM", "bird-rescue", SELECTOR}
                or name.startswith("bird/"), "unexpected boot member")
        with (boot/name).open("rb") as src:
            require(src.read(12)[4:] != b"eGON.BT0", "bootloader in OS payload")
    compatible(files, managed, CONTRACT["bootloader"], release=release, pinned=pinned)
    with gzip.open(boot/"bird-initramfs.cpio.gz") as src:
        overlay = src.read((16 << 20) + 1)
    require(len(overlay) <= 16 << 20 and
            overlay.count(f"BIRD_LOADER_RELEASE={release}\n".encode()) == 1 and
            f"RELEASE_ID={release}" in regular(boot/"bird/supervisor.sh").read_text().splitlines(),
            "wrong initramfs or supervisor release binding")
    for name, artifact in (("KERNEL", files["KERNEL"]), ("dtb.img", files["dtb.img"]),
                           (SYSTEM, managed[SYSTEM])):
        declared = [[int(r[3]), r[4]] for r in rows if r[:2] == ["input", name]]
        require(declared == [artifact], f"{name} mismatch")
    contract = (boot/"bird/bird-device-contract.tsv").read_text().splitlines()
    if slot is not None:
        require(slot in (2, 3), "unsupported SYSTEM slot")
        hook = (boot/"post-flash.sh").read_text().splitlines()
        for prefix, value in (("SYSTEM_SOURCE=", slot), ("STORAGE_SOURCE=", 5)):
            require([x for x in hook if x.startswith(prefix)] == [prefix+f"/dev/mmcblk0p{value}"],
                    "wrong SYSTEM or STORAGE binding")
    for key, value in (("dtb.compatible", CONTRACT["model"]), ("kernel.release", CONTRACT["kernel"]),
                       ("storage.content_device", "/dev/mmcblk0p6" if slot else "/dev/mmcblk0p2"),
                       ("storage.root_device", "/dev/mmcblk0p5" if slot else "/birddata/"+STORAGE)):
        require([line for line in contract if line.startswith(key+"\t")] ==
                [key+"\tstring\t"+value], "wrong device or ABI")
    options = []
    if "components.json" in managed:
        plan = json.loads((runtime/"components.json").read_bytes())
        options, packs = resolve(plan["options"])
        require(encode(plan) == encode(dict(schema=1, release=release, options=options, packs=packs)),
                "incompatible pack set")
        require(set(managed) == {SYSTEM, "components.json", *(f"packs/{p}.birdpack" for p in packs)},
                "missing or unexpected pack")
    else:
        require(set(managed) == {SYSTEM}, "unmanaged runtime")
    if managed[SYSTEM][1] == SPLIT_SHA:
        require("components.json" in managed, "split SYSTEM needs explicit selection")
        runner = regular(boot/"bird/run-content.sh").read_text()
        expected_routes = routes(options, {p:managed[f"packs/{p}.birdpack"][1] for p in packs})
        actual = "\n".join(line for line in runner.splitlines() if ") bird_mount_provider " in line)
        require(actual == expected_routes and f"/Bird/runtime/{release}/packs/" in runner and
                "&& bird_prepare_provider && start_display_and_services" in runner,
                "provider bindings differ from signed selection")
    native = "bird/core-routes.tsv"
    if native in files:
        require(managed[SYSTEM][1] == SPLIT_SHA and
                0 < files[native][0] < 16384, "native routes require a split SYSTEM")
        raw = (boot/native).read_bytes()
        facts = {}
        try:
            for row in raw.decode("ascii").splitlines()[1:]:
                _, core, pack, _, binary, info = row.split("\t")
                leaf = f"usr/lib/libretro/{core}_libretro."
                known = facts.setdefault(pack, {leaf+"so": binary, leaf+"info": info})
                require(known == {leaf+"so": binary, leaf+"info": info},
                        "inconsistent native provider identity")
            hashes = {p:managed[f"packs/{p}.birdpack"][1] for p in packs}
            require(raw == render_native(release, options, hashes, facts).encode("ascii"),
                    "native routes differ from signed selection")
        except (ValueError, KeyError) as err:
            raise ValueError("invalid native route table") from err
    return dict(release=release, boot=files, runtime=managed, options=options)


def paths(flash, data, name):
    return flash/"bird-releases"/release_id(name), data/"Bird/runtime"/name


def check_layout(flash, data):
    for p in (flash, data, flash/"bird-releases", flash/"extlinux", data/"Bird", data/"Bird/runtime"):
        require(p.is_dir() and not p.is_symlink(), "bad mount or managed directory")
    require(not any(p.name.lower().lstrip(".").startswith("bird-dev") for p in flash.iterdir())
            and not any("dev-current" in p.name.lower() for p in (flash/"bird-releases").iterdir()),
            "development state present")
    require(regular(data/"Bird/layout").read_text().strip() == CONTRACT["layout"], "wrong card layout")
    state = regular(data/STORAGE)
    with state.open("rb") as f:
        f.seek(1080)
        require(state.stat().st_size == 256*1024**2 and f.read(2) == b"\x53\xef", "missing STORAGE")


def current(flash, data):
    check_layout(flash, data)
    name = selected(flash/SELECTOR)
    boot, runtime = paths(flash, data, name)
    active = validate(boot, runtime)
    require(active["release"] == name and (boot/SELECTOR).read_bytes() == (flash/SELECTOR).read_bytes(),
            "damaged selector")
    return active


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sign(flash, data, bundle, key):
    bundle_entries(bundle, False)
    old = current(flash, data)
    new = validate(bundle/"boot", bundle/"runtime")
    require(old["release"].lower() != new["release"].lower(), "release ID reused")
    # Empty directories have no digest. Reject an unowned one before signing,
    # without reading the payload a second time.
    for tree in ("boot", "runtime"):
        names = {name for name, _ in inventory_paths(bundle/tree, managed=new[tree])}
        require(names == new[tree].keys(), "bundle changed before signing")
    body = encode(dict(contract=CONTRACT, base=old, target=new))
    signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key], input=body)
    for name, buf in (("update.json", body), ("update.sig", signature)):
        with (bundle/name).open("xb") as f:
            f.write(buf)


def signed_transition(bundle, public):
    # Recovery needs the signed inventory even if the download was lost.
    for name, limit in (("update.json", 1 << 20), ("update.sig", 8192)):
        require(0 < regular(bundle/name).stat().st_size <= limit, "invalid update metadata size")
    body = regular(bundle/"update.json").read_bytes()
    subprocess.run(["openssl", "dgst", "-sha256", "-verify", public,
                    "-signature", regular(bundle/"update.sig")], input=body,
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    meta = json.loads(body)
    # JSON true and 1.0 compare equal to Python's 1 but are not valid epochs.
    require(isinstance(meta, dict) and meta.keys() == {"contract", "base", "target"}
            and encode(meta["contract"]) == encode(CONTRACT) and body == encode(meta),
            "incompatible update")
    for side in ("base", "target"):
        release = meta[side]
        require(isinstance(release, dict) and release.keys() == {"release", "boot", "runtime", "options"}
                and isinstance(release["options"], list)
                and all(isinstance(k, str) for k in release["options"]), "invalid signed release")
        for key in ("boot", "runtime"):
            files = release[key]
            require(isinstance(files, dict) and all(
                isinstance(v, list) and len(v) == 2 and type(v[0]) is int and v[0] >= 0
                and isinstance(v[1], str) and re.fullmatch("[0-9a-f]{64}", v[1])
                for v in files.values()), "invalid signed inventory")
    require(release_id(meta["base"]["release"]).lower() !=
            release_id(meta["target"]["release"]).lower(), "same release")
    return meta


def match_selection(plan, target):
    """The verifying trust domain owns the SYSTEM pin, never the plan or ZIP."""
    import selection

    selection.validate(plan)
    managed = target["runtime"]
    # Neither a legacy full SYSTEM nor a release name identifies a fixed
    # source build profile or its languages.
    require(plan["profile"] == "packs" and SYSTEM in managed and managed[SYSTEM][1] == SPLIT_SHA
            and "components.json" in managed, "no verified selection binding for this SYSTEM profile")
    options, packs = resolve(plan["options"])
    require(target["options"] == options
            and set(managed) == {SYSTEM, "components.json", *(f"packs/{p}.birdpack" for p in packs)},
            "signed update differs from requested provider selection")


def verify(bundle, public, *, plan=None):
    bundle_entries(bundle, True)
    meta = signed_transition(bundle, public)
    target = meta["target"]
    require(validate(bundle/"boot", bundle/"runtime", expected=target) == target, "altered bundle")
    if plan is not None:
        match_selection(plan, target)
    return meta


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def sync_volume(path):
    # Directory fsync alone left FAT allocation chains and exFAT directory
    # checksums stale across a VM reset. Physical writers run on Linux only.
    if sys.platform != "linux":
        return
    import ctypes
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if ctypes.CDLL(None, use_errno=True).syncfs(fd) != 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), str(path))
    finally:
        os.close(fd)


def publish(source, target, expected, path):
    # A power cut can leave this reserved file. Never follow it or truncate
    # another inode. The stage and selector each own one scratch name.
    if not target.parent.exists():
        target.parent.mkdir(parents=True)
        sync_volume(target.parent)
    if os.path.lexists(path):
        regular(path).unlink()
    temp = path.open("xb")
    try:
        with temp:
            with regular(source).open("rb") as f:
                require(os.fstat(f.fileno()).st_size == expected[0], "source length changed")
                shutil.copyfileobj(f, temp)
            temp.flush()
            os.fsync(temp.fileno())
        require(record(path) == expected, "failed staged readback")
        # Make the scratch allocation durable before moving it. Flush the
        # renamed file before reusing the same scratch entry for another file.
        sync_volume(path.parent)
        os.replace(path, target)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    sync_dir(target.parent)
    if path.parent != target.parent:
        sync_dir(path.parent)
    sync_volume(target.parent)


def staging(dest):
    return dest.with_name("."+dest.name+".installing")


def exact_names(parent, *names):
    # A FAT lookup may also succeed through a case variant or an 8.3 alias.
    # Require a matching directory entry before claiming any existing path.
    folded = {name.casefold() for name in names}
    seen = set()
    for entry in parent.iterdir():
        if entry.name.rstrip(". ").casefold() in folded:
            require(entry.name in names and entry.name not in seen, "ambiguous managed path")
            seen.add(entry.name)
    for name in names:
        require(name in seen or not os.path.lexists(parent/name), "unexpected short-name alias")


def write_budget(root, files, names):
    # Never credit a sparse file's logical size or another hard link's blocks.
    payload = sum(files[k][0] for k in names)
    reclaim = 0
    if os.path.lexists(root/SCRATCH):
        info = regular(root/SCRATCH).stat()
        if info.st_nlink == 1:
            reclaim = min(payload, info.st_size, info.st_blocks*512)
    return payload + len(names)*PER_FILE - reclaim


def remaining(dest, files, *, details=False):
    require(all(k.split("/")[0].lower() != SCRATCH for k in files), "reserved name")
    partial = staging(dest)
    exact_names(dest.parent, dest.name, partial.name)
    complete = os.path.lexists(dest)
    if complete:
        require(not os.path.lexists(partial), "both staged and partial releases present")
        present = inventory(dest, managed=files)
        require(present == files, "release collision")
    else:
        present = inventory(partial, managed=files, interrupted=True) if os.path.lexists(partial) else {}
        require(all(files.get(k) == v for k, v in present.items()), "unexpected partial file")
    missing = files.keys() - present.keys()
    needed = write_budget(partial, files, missing) if not complete else 0
    if details:
        return dict(complete=complete, files_to_copy=len(missing), payload_bytes=sum(files[k][0] for k in missing),
                    staging_bytes=needed)
    return needed


def reserve(parent, key, needed, charged, capacity, operation):
    if not needed:
        return
    # Directory rehearsals (unlike the two physical volumes) may share a disk.
    device = parent.stat().st_dev
    charged[device] = charged.get(device, 0) + needed
    free = capacity(parent)
    require(free >= charged[device], f"insufficient {key} {operation} capacity: "
            f"need {charged[device]} bytes on filesystem, {free} free")
    require(os.access(parent, os.W_OK), f"{key} {operation} directory is read-only")


def check_selector_scratch(flash):
    directory = flash/"extlinux"
    exact_names(directory, SCRATCH, Path(SELECTOR).name)
    if os.path.lexists(directory/SCRATCH):
        regular(directory/SCRATCH)
    require(os.access(directory, os.W_OK), "selector directory is read-only")


def prepare(flash, data, meta, active, capacity):
    old, new = meta["base"], meta["target"]
    report = dict(active=active["release"], target=new["release"], options=new["options"])
    if active == new:
        return dict(report, action="already-active")
    require(active == old, "wrong installed base")
    check_selector_scratch(flash)
    boot, runtime = paths(flash, data, new["release"])
    charged = {}
    for dest, key in ((runtime, "runtime"), (boot, "boot")):
        tree = remaining(dest, new[key], details=True)
        # An already-published DATA tree only needs verification and a flush.
        margin = MARGIN if key == "boot" or not tree["complete"] else 0
        tree["required_bytes"] = tree["staging_bytes"] + margin
        reserve(dest.parent, key, tree["required_bytes"], charged, capacity, "staging")
        report[key] = tree
    return dict(report, action="install")


def preflight(flash, data, bundle, public, *, plan=None, capacity=lambda path: shutil.disk_usage(path).free):
    """Read-only snapshot. Install always checks the actual card and bundle again."""
    meta = verify(bundle, public, plan=plan)
    return prepare(flash, data, meta, current(flash, data), capacity)


def stage(source, dest, files, checkpoint):
    # Each release ID is immutable. A restart may reuse only identical files.
    if dest.exists():
        require(inventory(dest, managed=files) == files, "release collision")
        sync_volume(dest.parent)
        return
    partial = staging(dest)
    partial.mkdir(exist_ok=True)
    sync_dir(partial.parent)
    sync_volume(partial.parent)
    if os.path.lexists(partial/SCRATCH):
        regular(partial/SCRATCH).unlink()
    for name in sorted(files, key=lambda k: (k == ".complete", k)):
        path = partial/name
        if not path.exists():
            publish(source/name, path, files[name], partial/SCRATCH)
            checkpoint("file")
    require(inventory(partial, managed=files) == files, "incomplete stage")
    for directory in sorted(partial.rglob("*"), reverse=True):
        if directory.is_dir():
            sync_dir(directory)
    sync_dir(partial)
    sync_volume(partial)
    os.rename(partial, dest)
    sync_dir(dest.parent)
    sync_volume(dest.parent)


def identity(path):
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def retirement_files(root, files):
    exact_names(root.parent, root.name)
    if not os.path.lexists(root):
        return None
    present = {}
    directories = {root.parent, root}
    for name, path in inventory_paths(root, managed=files):
        directories.add(path.parent)
        present[name] = identity(path)
        require(name in files and record(path) == files[name], "changed retirement candidate")
    require(all(os.access(p, os.W_OK | os.X_OK) for p in directories),
            "retirement directory is read-only")
    return present


def retire(root, present, checkpoint, files):
    if present is None:
        return
    require(root.is_dir() and not root.is_symlink(), "changed retirement tree")
    for name, original in present.items():
        # Catch a replaced/edited entry between verification of both volumes
        # and its unlink. Not a substitute for exclusive card access (FAT times
        # can be coarse). No second read of the entire retiring SYSTEM.
        path = root/name
        require(identity(path) == original, "retirement candidate changed after verification")
        path.unlink()
        checkpoint("cleanup")
    allowed = owned_directories(files)
    for directory in sorted(root.rglob("*"), reverse=True):
        require(directory.relative_to(root).as_posix() in allowed, "changed retirement directory")
        directory.rmdir()
    root.rmdir()
    sync_dir(root.parent)
    sync_volume(root.parent)


def install(flash, data, bundle, public, *, accept=False, plan=None, checkpoint=lambda step: None,
            capacity=lambda path: shutil.disk_usage(path).free):
    meta = verify(bundle, public, plan=plan)
    old, new = meta["base"], meta["target"]
    active = current(flash, data)
    if active == new:
        # A retry may still see cached bytes after a failed final flush.
        sync_volume(data)
        sync_volume(flash)
    if accept:
        require(active == new, "new release not active")
        # Check both filesystems before dismantling either half of the base.
        roots = paths(flash, data, old["release"])
        candidates = [(root, retirement_files(root, old[key]), old[key])
                      for root, key in zip(roots, ("boot", "runtime"))]
        for root, present, files in candidates:
            retire(root, present, checkpoint, files)
        return
    if active == new:
        return
    prepare(flash, data, meta, active, capacity)
    boot, runtime = paths(flash, data, new["release"])
    checkpoint("preflight")
    stage(bundle/"runtime", runtime, new["runtime"], checkpoint)
    checkpoint("runtime")
    stage(bundle/"boot", boot, new["boot"], checkpoint)
    checkpoint("boot")
    require(validate(boot, runtime) == new and current(flash, data) == old, "stage or base changed")
    checkpoint("verified")
    check_selector_scratch(flash)
    publish(boot/SELECTOR, flash/SELECTOR, new["boot"][SELECTOR], flash/"extlinux"/SCRATCH)
    checkpoint("activated")
    require(current(flash, data) == new, "activation failed")


def revert(flash, data, bundle, public):
    """Reader only. Undo this exact activation before acceptance, without deleting either OS."""
    check_layout(flash, data)
    meta = signed_transition(bundle, public)
    base, target = meta["base"], meta["target"]
    boot, runtime = paths(flash, data, base["release"])
    require(validate(boot, runtime) == base, "damaged recovery base")
    selector = flash/SELECTOR
    active = record(selector)
    if active == base["boot"][SELECTOR]:
        sync_volume(flash)
        return
    require(active == target["boot"][SELECTOR], "expected signed target selector")
    check_selector_scratch(flash)
    publish(boot/SELECTOR, selector, base["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == base, "reversion failed")


def check_restore_target(flash, data, target):
    """Identify the installed variant even when the kernel or SYSTEM is damaged."""
    check_layout(flash, data)
    boot, runtime = paths(flash, data, target["release"])
    for root in (boot, runtime):
        exact_names(root.parent, root.name)
    require(boot.is_dir() and not boot.is_symlink(), "missing installed boot tree")
    # A release name alone can match a different USB profile or provider set.
    require(any(os.path.lexists(boot/name) and record(boot/name) == target["boot"][name]
                for name in ("deploy-manifest.tsv", ".complete")), "wrong installed manifest")
    # Two valid provider selections can have byte-identical boot trees.
    # A missing/torn plan can be recovered from the operator's signed receipt,
    # but a surviving different selection is not a request to reconfigure.
    if os.path.lexists(runtime):
        require(runtime.is_dir() and not runtime.is_symlink(), "unsafe runtime tree")
        path = runtime/"components.json"
        if os.path.lexists(path):
            require(regular(path).stat().st_size <= 1 << 20, "oversized installed selection")
            try:
                plan = json.loads(path.read_bytes())
            except ValueError:
                plan = None
            if isinstance(plan, dict) and {"release", "options"} <= plan.keys():
                require(plan["release"] == target["release"] and plan["options"] == target["options"],
                        "different installed component selection")
    selector = flash/SELECTOR
    if os.path.lexists(selector):
        require(b"dev-current" not in regular(selector).read_bytes().lower(), "development selector")
        try:
            active = selected(selector)
        except (ValueError, UnicodeError):
            active = None
        require(active in (None, target["release"]), "another release selected")
    return boot, runtime


def restore(flash, data, bundle, public, release, *, capacity=lambda path: shutil.disk_usage(path).free):
    """Exclusive reader only. Restore this same signed OS after file damage."""
    target = verify(bundle, public)["target"]
    require(release == target["release"], "specify the signed target")
    boot, runtime = check_restore_target(flash, data, target)
    selector = flash/SELECTOR
    fix_selector = not os.path.lexists(selector) or record(selector) != target["boot"][SELECTOR]
    if fix_selector:
        check_selector_scratch(flash)
    plans = []
    charged = {}
    for root, key in ((runtime, "runtime"), (boot, "boot")):
        files = target[key]
        present = inventory(root, managed=files, interrupted=True) if os.path.lexists(root) else {}
        require(not any(name.split("/")[0].lower() == SCRATCH for name in files)
                and present.keys() <= files.keys(),
                "unexpected installed file")
        changes = [name for name in files if present.get(name) != files[name]]
        if changes or (key == "boot" and fix_selector):
            needed = write_budget(root, files, changes) + MARGIN
            reserve(root.parent, key, needed, charged, capacity, "restoration")
        plans.append((root, key, changes, os.path.lexists(root/SCRATCH)))

    for root, key, changes, interrupted in plans:
        if interrupted:
            regular(root/SCRATCH).unlink()
            sync_dir(root)
        for name in sorted(changes, key=lambda k: (k == ".complete", k)):
            publish(bundle/key/name, root/name, target[key][name], root/SCRATCH)
        sync_volume(root)
    # The selector is last, even when the only surviving copy was torn.
    repair(flash, data, bundle, public, release)
    require(current(flash, data) == target, "restoration failed")


def repair(flash, data, bundle, public, release):
    """External A repair only. No release inference, fallback or dev recovery."""
    check_layout(flash, data)
    meta = signed_transition(bundle, public)
    choices = [meta[k] for k in ("base", "target") if meta[k]["release"] == release]
    require(len(choices) == 1, "specify one signed release")
    expected = choices[0]
    boot, runtime = paths(flash, data, release)
    require(validate(boot, runtime) == expected, "damaged repair candidate")
    selector = flash/SELECTOR
    if os.path.lexists(selector):
        original = regular(selector).read_bytes()
        require(b"dev-current" not in original.lower(), "development selector")
        try:
            name = selected(selector)
        except (ValueError, UnicodeError):
            name = None
        if name is not None:
            existing, _ = paths(flash, data, name)
            require(not existing.is_symlink(), "unsafe selector")
            candidate = existing/SELECTOR
            if candidate.exists() and regular(candidate).read_bytes() == original:
                require(name == release, "refusing to switch an intact selector")
                sync_volume(flash)
                return
    check_selector_scratch(flash)
    publish(boot/SELECTOR, selector, expected["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == expected, "selector repair failed")


# One build, one bundle (docs/ONE_BUILD_UPDATE.md). A signed description of
# one build replaces the signed old-and-new pair: whatever the card ran, the
# same bundle installs, updates to and repairs this build. The card keeps the
# installed build's description beside its runtime tree, and an install first
# checks the installed files against it, so an unknown card is never a base.
BUILD_SCHEMA = "bird-build-v1"
BUILD_MEMBERS = ("build.json", "build.sig")


def build_contract():
    return {k: v for k, v in CONTRACT.items() if k not in ("bootloader", "boundary_trial")}


def described(root, release):
    """The stored description's two files for an installed build."""
    return [root/"Bird/runtime"/f"{release_id(release)}.{name}" for name in BUILD_MEMBERS]


def sign_build(bundle, key, number, follows, loaders):
    require(type(number) is int and type(follows) is int and 0 <= follows <= number,
            "build numbers must satisfy 0 <= follows <= build")
    require(loaders and all(x in BUILD_LOADERS for x in loaders), "unknown loader")
    require({p.name for p in bundle.iterdir()} == {"boot", "runtime"}, "unexpected bundle member")
    target = validate(bundle/"boot", bundle/"runtime", pinned=False)
    for tree in ("boot", "runtime"):
        names = {name for name, _ in inventory_paths(bundle/tree, managed=target[tree])}
        require(names == target[tree].keys(), "bundle changed before signing")
    body = encode(dict(target, schema=BUILD_SCHEMA, contract=build_contract(), build=number,
                       follows=follows, loaders=sorted(set(loaders))))
    signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key], input=body)
    for name, buf in zip(BUILD_MEMBERS, (body, signature)):
        with (bundle/name).open("xb") as f:
            f.write(buf)


def check_signature(body, signature, public):
    """RSA PKCS#1 v1.5 with SHA-256, as openssl signs and bird-rescue checks.
    Handhelds have Python and no openssl command."""
    try:
        lines = regular(public).read_text().strip().splitlines()
        require(lines[0] == "-----BEGIN PUBLIC KEY-----" and lines[-1] == "-----END PUBLIC KEY-----", "")
        der = base64.b64decode("".join(lines[1:-1]), validate=True)
        size = next(n for n in (256, 384, 512) if len(der) == n + 38)
        # The one DER form of an RSA key this long with exponent 65537.
        head = bytes.fromhex("30820000300d06092a864886f70d01010105000382000000308200000282000000")
        for at, length in ((2, size+34), (21, size+15), (26, size+10), (30, size+1)):
            head = head[:at] + length.to_bytes(2, "big") + head[at+2:]
        require(der[:33] == head and der[-5:] == bytes.fromhex("0203010001") and der[33] & 0x80, "")
    except (ValueError, IndexError, StopIteration):
        raise ValueError("expected an RSA public key of 2048, 3072 or 4096 bits, exponent 65537") from None
    modulus = int.from_bytes(der[33:-5], "big")
    value = int.from_bytes(signature, "big")
    digest = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(body).digest()
    padded = b"\0\1" + b"\xff"*(size-3-len(digest)) + b"\0" + digest
    require(len(signature) == size and value < modulus
            and pow(value, 65537, modulus).to_bytes(size, "big") == padded, "signature verification failed")


def read_description(body_path, sig_path, public):
    for path, limit in ((body_path, 1 << 20), (sig_path, 8192)):
        require(0 < regular(path).stat().st_size <= limit, "invalid build description size")
    body = body_path.read_bytes()
    check_signature(body, sig_path.read_bytes(), public)
    desc = json.loads(body)
    require(isinstance(desc, dict) and body == encode(desc) and desc.keys() ==
            {"schema", "contract", "release", "build", "follows", "loaders", "boot", "runtime", "options"}
            and desc["schema"] == BUILD_SCHEMA and desc["contract"] == build_contract()
            and type(desc["build"]) is int and type(desc["follows"]) is int
            and 0 <= desc["follows"] <= desc["build"]
            and isinstance(desc["loaders"], list) and isinstance(desc["options"], list),
            "incompatible build description")
    release_id(desc["release"])
    for key in ("boot", "runtime"):
        files = desc[key]
        require(isinstance(files, dict) and all(
            isinstance(v, list) and len(v) == 2 and type(v[0]) is int and v[0] >= 0
            and isinstance(v[1], str) and re.fullmatch("[0-9a-f]{64}", v[1])
            for v in files.values()), "invalid signed inventory")
    # The operator names the installed loader; the build must admit it.
    require(CONTRACT["bootloader"] in desc["loaders"], "build not signed for the installed loader")
    return desc


def tree_of(desc):
    return {k: desc[k] for k in ("release", "boot", "runtime", "options")}


def verify_build(bundle, public):
    require({p.name for p in bundle.iterdir()} == {"boot", "runtime", *BUILD_MEMBERS},
            "unexpected bundle member")
    desc = read_description(*(bundle/n for n in BUILD_MEMBERS), public)
    require(validate(bundle/"boot", bundle/"runtime", expected=desc, pinned=False) == tree_of(desc),
            "altered bundle")
    return desc


def installed_build(flash, data, public, release=None):
    """The selected (or named) build, only if its files match its signed description."""
    check_layout(flash, data)
    name = selected(flash/SELECTOR) if release is None else release
    body, sig = described(data, name)
    require(os.path.lexists(body) and os.path.lexists(sig),
            "installed build has no signed description: repair it with a reader first")
    desc = read_description(body, sig, public)
    require(desc["release"] == name, "description names another build")
    boot, runtime = paths(flash, data, name)
    try:
        intact = validate(boot, runtime, expected=desc, pinned=False) == tree_of(desc)
    except (OSError, ValueError, KeyError, UnicodeError, EOFError):
        intact = False
    require(intact, "installed files differ from their signed description: repair the build first")
    if release is None:
        require((boot/SELECTOR).read_bytes() == (flash/SELECTOR).read_bytes(), "damaged selector")
    return desc


def stored_builds(data):
    names = set()
    for entry in (data/"Bird/runtime").iterdir():
        for suffix in ("."+BUILD_MEMBERS[0], "."+BUILD_MEMBERS[1]):
            if entry.name.endswith(suffix):
                names.add(entry.name[:-len(suffix)])
    return sorted(names)


def publish_description(bundle, data, desc):
    for source, target in zip((bundle/n for n in BUILD_MEMBERS), described(data, desc["release"])):
        expected = record(source)
        if not (os.path.lexists(target) and record(target) == expected):
            publish(source, target, expected, target.parent/SCRATCH)


def select_build(flash, data, desc, public):
    boot, _ = paths(flash, data, desc["release"])
    check_selector_scratch(flash)
    publish(boot/SELECTOR, flash/SELECTOR, desc["boot"][SELECTOR], flash/"extlinux"/SCRATCH)
    require(installed_build(flash, data, public) == desc, "activation failed")


def install_build(flash, data, bundle, public, *, checkpoint=lambda step: None,
                  capacity=lambda path: shutil.disk_usage(path).free):
    target = verify_build(bundle, public)
    active = installed_build(flash, data, public)
    if active == target:
        publish_description(bundle, data, target)
        sync_volume(data)
        sync_volume(flash)
        return dict(action="already-active", release=target["release"])
    require(active["release"].lower() != target["release"].lower(), "release ID reused")
    require(target["build"] > active["build"], "older build: switch back instead")
    require(active["build"] >= target["follows"], "build skipped: install the intermediate build first")
    others = [n for n in stored_builds(data) if n not in (active["release"], target["release"])]
    require(not others, "accept or switch back the previous update first")
    check_selector_scratch(flash)
    boot, runtime = paths(flash, data, target["release"])
    charged = {}
    for dest, key in ((runtime, "runtime"), (boot, "boot")):
        tree = remaining(dest, target[key], details=True)
        margin = MARGIN if key == "boot" or not tree["complete"] else 0
        reserve(dest.parent, key, tree["staging_bytes"] + margin, charged, capacity, "staging")
    checkpoint("preflight")
    stage(bundle/"runtime", runtime, target["runtime"], checkpoint)
    checkpoint("runtime")
    stage(bundle/"boot", boot, target["boot"], checkpoint)
    checkpoint("boot")
    publish_description(bundle, data, target)
    checkpoint("described")
    require(installed_build(flash, data, public, target["release"]) == target and
            installed_build(flash, data, public) == active, "stage or base changed")
    checkpoint("verified")
    select_build(flash, data, target, public)
    checkpoint("activated")
    return dict(action="installed", release=target["release"], previous=active["release"])


def accept_build(flash, data, public, *, checkpoint=lambda step: None):
    """Delete every other build. Irreversible: run only after the new build passed."""
    active = installed_build(flash, data, public)
    for name in stored_builds(data):
        if name == active["release"]:
            continue
        files = [p for p in described(data, name) if os.path.lexists(p)]
        desc = read_description(*described(data, name), public) if len(files) == 2 else None
        roots = paths(flash, data, name)
        if desc is not None:
            candidates = [(root, retirement_files(root, desc[key]), desc[key])
                          for root, key in zip(roots, ("boot", "runtime"))]
            for root, present, tree in candidates:
                retire(root, present, checkpoint, tree)
        else:
            require(not any(os.path.lexists(r) for r in roots), "undescribed build trees")
        for path in files:
            path.unlink()
            checkpoint("cleanup")
        sync_dir(data/"Bird/runtime")
        sync_volume(data)
    return dict(action="accepted", release=active["release"])


def revert_build(flash, data, public):
    """Before acceptance only: select the previous build again, deleting nothing."""
    active = installed_build(flash, data, public)
    others = [n for n in stored_builds(data) if n != active["release"]]
    require(len(others) == 1, "no previous build to switch back to")
    previous = installed_build(flash, data, public, others[0])
    if previous["build"] > active["build"]:
        sync_volume(flash)  # A retry after the selector already moved back.
        return dict(action="reverted", release=active["release"])
    select_build(flash, data, previous, public)
    return dict(action="reverted", release=previous["release"])


def repair_build(flash, data, bundle, public, *, capacity=lambda path: shutil.disk_usage(path).free):
    """Rewrite only missing or damaged files of this exact build, then its selector."""
    target = verify_build(bundle, public)
    boot, runtime = check_restore_target(flash, data, tree_of(target))
    charged = {}
    plans = []
    for root, key in ((runtime, "runtime"), (boot, "boot")):
        files = target[key]
        present = inventory(root, managed=files, interrupted=True) if os.path.lexists(root) else {}
        require(not any(name.split("/")[0].lower() == SCRATCH for name in files)
                and present.keys() <= files.keys(), "unexpected installed file")
        changes = [name for name in files if present.get(name) != files[name]]
        if changes:
            reserve(root.parent, key, write_budget(root, files, changes) + MARGIN, charged, capacity,
                    "restoration")
        plans.append((root, key, changes, os.path.lexists(root/SCRATCH)))
    for root, key, changes, interrupted in plans:
        root.mkdir(parents=True, exist_ok=True)
        if interrupted:
            regular(root/SCRATCH).unlink()
            sync_dir(root)
        for name in sorted(changes, key=lambda k: (k == ".complete", k)):
            publish(bundle/key/name, root/name, target[key][name], root/SCRATCH)
        sync_volume(root)
    publish_description(bundle, data, target)
    if not (os.path.lexists(flash/SELECTOR) and record(flash/SELECTOR) == target["boot"][SELECTOR]):
        select_build(flash, data, target, public)
    require(installed_build(flash, data, public) == target, "repair failed")
    return dict(action="repaired", release=target["release"])


def build_main(argv):
    parser = argparse.ArgumentParser(prog="offline.py", description="One-build bundles (docs/ONE_BUILD_UPDATE.md)")
    parser.add_argument("action", choices=["build-sign", "build-verify", "build-install", "build-accept",
                                           "build-revert", "build-repair"])
    parser.add_argument("--loader", choices=BUILD_LOADERS, default=CONTROL,
                        help="SHA-256 of the loader installed on this card")
    parser.add_argument("--build", type=int, help="build-sign: this build's number")
    parser.add_argument("--follows", type=int, help="build-sign: lowest build it may replace")
    parser.add_argument("--admit", action="append", choices=BUILD_LOADERS, help="build-sign: admitted loaders")
    parser.add_argument("paths", type=Path, nargs="+")
    a = parser.parse_args(argv)
    CONTRACT["bootloader"] = a.loader
    shapes = {"build-sign": 2, "build-verify": 2, "build-install": 4, "build-accept": 3,
              "build-revert": 3, "build-repair": 4}
    if len(a.paths) != shapes[a.action]:
        parser.error({2: "give BUNDLE KEY", 3: "give FLASH DATA PUBLIC_KEY",
                      4: "give FLASH DATA BUNDLE PUBLIC_KEY"}[shapes[a.action]])
    if (a.action == "build-sign") != (a.build is not None and a.follows is not None):
        parser.error("--build and --follows belong to build-sign only, and it needs both")
    if shapes[a.action] > 2 and sys.platform == "darwin" and any(
            p.is_mount() or str(p.resolve()).startswith("/Volumes/") for p in a.paths[:2]):
        parser.error("use disposable directories on macOS, never write BIRD with macOS FAT")
    try:
        if a.action == "build-sign":
            sign_build(a.paths[0], a.paths[1], a.build, a.follows, a.admit or [a.loader])
            return
        if a.action == "build-verify":
            desc = verify_build(*a.paths)
            print(encode({k: desc[k] for k in ("release", "build", "follows", "loaders", "options")}).decode())
            return
        flash, data, *rest = a.paths
        result = {"build-install": lambda: install_build(flash, data, *rest),
                  "build-accept": lambda: accept_build(flash, data, *rest),
                  "build-revert": lambda: revert_build(flash, data, *rest),
                  "build-repair": lambda: repair_build(flash, data, *rest)}[a.action]()
        print(encode(result).decode())
    except subprocess.CalledProcessError:
        parser.exit(1, f"offline.py: {a.action} stopped: signing failed\n")
    except (OSError, ValueError, KeyError, EOFError) as error:
        parser.exit(1, f"offline.py: {a.action} stopped: {error}\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0].startswith("build-"):
        return build_main(argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sign", "verify", "plan", "install", "accept", "repair", "revert", "restore"])
    parser.add_argument("--loader", choices=LOADERS, default=CONTROL,
                        help="independently verified trial loader SHA-256")
    parser.add_argument("--release", help="explicit signed release for external repair")
    parser.add_argument("--selection", type=Path, help="restrict verify, plan or install to this selection")
    parser.add_argument("--boundary-trial", action="store_true")
    for field in ("flash", "data"):
        parser.add_argument(field, type=Path, nargs="?", help="required except for verify")
    for field in ("bundle", "key"):
        parser.add_argument(field, type=Path)
    a = parser.parse_args(argv)
    if a.action == "verify":
        if a.flash or a.data:
            parser.error("verify takes only BUNDLE TRUSTED_PUBLIC")
    elif not a.flash or not a.data:
        parser.error("provide FLASH DATA BUNDLE KEY")
    if a.selection and a.action not in ("verify", "plan", "install"):
        parser.error("--selection is only for verify, plan and install")
    CONTRACT["bootloader"] = a.loader
    if a.boundary_trial:
        CONTRACT["boundary_trial"] = True
    if (a.action in ("repair", "restore")) != bool(a.release):
        parser.error("repair and restore require --release")
    try:
        plan = None
        if a.selection:
            import selection
            plan = selection.read(a.selection)
        if a.action == "verify":
            meta = verify(a.bundle, a.key, plan=plan)
            print(encode(dict(base=meta["base"]["release"], target=meta["target"]["release"],
                              options=meta["target"]["options"])).decode())
            return
        if a.action == "plan":
            print(encode(preflight(a.flash, a.data, a.bundle, a.key, plan=plan)).decode())
            return
        if a.action == "sign":
            sign(a.flash, a.data, a.bundle, a.key)
            return
        if sys.platform == "darwin" and any(p.is_mount() or str(p.resolve()).startswith("/Volumes/")
                                            for p in (a.flash, a.data)):
            parser.error("use disposable directories on macOS, never write BIRD with macOS FAT")
        if a.action == "revert":
            revert(a.flash, a.data, a.bundle, a.key)
        elif a.action == "restore":
            restore(a.flash, a.data, a.bundle, a.key, a.release)
        elif a.action == "repair":
            repair(a.flash, a.data, a.bundle, a.key, a.release)
        else:
            install(a.flash, a.data, a.bundle, a.key, accept=a.action=="accept", plan=plan)
    except subprocess.CalledProcessError:
        reason = "signing failed" if a.action == "sign" else "signature verification failed"
        parser.exit(1, f"offline.py: {a.action} stopped: {reason}\n")
    except (OSError, ValueError, KeyError, EOFError) as error:
        parser.exit(1, f"offline.py: {a.action} stopped: {error}\n")


if __name__ == "__main__":
    main()
