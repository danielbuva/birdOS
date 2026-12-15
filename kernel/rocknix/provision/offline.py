#!/usr/bin/env python3
"""Signed update rehearsal for layout A. Only operates on offline directory pairs."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from components import resolve, routes, SPLIT_SHA
from layout import STORAGE

CONTRACT = dict(schema="bird-offline-v1", model="anbernic,rg34xx-sp", soc="H700",
                layout="bird-layout-v1-A", state=1, packs=1, kernel="7.0.11",
                modules="7.0.11", key_epoch=1,
                bootloader="e739931c5f1e17724c46da492ae0a33fefc1347c01695aa09ccffbd4ec1775f7")
SELECTOR = "extlinux/extlinux.conf"
SYSTEM = "ROCKNIX-SYSTEM"
SCRATCH = ".bird-write"
# Local trials only. The operator, not a bundle, selects the installed loader.
CONTROL = CONTRACT["bootloader"]
LOADERS = {
    CONTROL: 17_563_981,
    "7b7ddd64b450d6122ea498cefa932887b75fab73a80a3f52cb496a8f8290b582": 62 << 20,
    "c87e6cbd76cc3ce7e5abc0c02723b057912cd71cb7c80c19725c762f150d25a2": 62 << 20,
    "250f2996c801ab470a0b7c45c35d0f2ec8cbbfc83b908ee17d724af33afbb3cd": 62 << 20,
}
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


def compatible(files, managed, loader, *, release=None):
    require(loader in LOADERS, "unsupported loader, check the reader maintenance procedure")
    size, kernel = files["KERNEL"]
    require(0 < size <= LOADERS[loader], "kernel exceeds installed loader limit")
    pairing = kernel, files["dtb.img"][1], managed[SYSTEM][1]
    if kernel == LIMIT_SLAB or release == "v6.23-size":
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


def inventory(root):
    require(root.is_dir() and not root.is_symlink(), "missing component tree")
    files = {}
    folded = set()
    for p in root.rglob("*"):
        name = p.relative_to(root).as_posix()
        require(not p.is_symlink() and re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
                and not p.name.endswith(".") and name.lower() not in folded, "unsafe path")
        folded.add(name.lower())
        if not p.is_dir():
            files[name] = record(p)
    return files


def release_id(value):
    require(re.fullmatch(r"v[0-9][a-zA-Z0-9_.-]{0,62}", value) and ".." not in value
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


def validate(boot, runtime, *, slot=None):
    release = selected(boot/SELECTOR)
    files = inventory(boot)
    managed = inventory(runtime)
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
    require(inputs in INPUT_SETS,
            "manifest inputs incompatible with boot hook")
    require({"KERNEL", "dtb.img", "bird-initramfs.cpio.gz", "post-flash.sh", "mount-storage.sh",
             "bird/bird-launcher", "bird/bird-device-contract.tsv", SELECTOR} <= expected.keys()
            and expected == {k:v for k,v in files.items() if k not in (manifest, ".complete")},
            "payload inventory mismatch")
    for name in files:
        require(name in {manifest, ".complete", "KERNEL", "dtb.img", "bird-initramfs.cpio.gz",
                         "post-flash.sh", "mount-storage.sh", "SYSTEM", SELECTOR}
                or name.startswith("bird/"), "unexpected boot member")
        with (boot/name).open("rb") as src:
            require(src.read(12)[4:] != b"eGON.BT0", "bootloader in OS payload")
    compatible(files, managed, CONTRACT["bootloader"], release=release)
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
        require(plan == dict(schema=1, release=release, options=options, packs=packs),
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
    require(meta["contract"] == CONTRACT and body == encode(meta), "incompatible update")
    require(release_id(meta["base"]["release"]).lower() !=
            release_id(meta["target"]["release"]).lower(), "same release")
    return meta


def verify(bundle, public):
    bundle_entries(bundle, True)
    meta = signed_transition(bundle, public)
    require(validate(bundle/"boot", bundle/"runtime") == meta["target"], "altered bundle")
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
    try:
        with path.open("xb") as temp:
            with regular(source).open("rb") as f:
                shutil.copyfileobj(f, temp)
            temp.flush()
            os.fsync(temp.fileno())
        require(record(path) == expected, "failed staged readback")
        # Make the scratch allocation durable before moving it. Flush the
        # renamed file before reusing the same scratch entry for another file.
        sync_volume(path.parent)
        os.replace(path, target)
        sync_dir(target.parent)
        if path.parent != target.parent:
            sync_dir(path.parent)
        sync_volume(target.parent)
    finally:
        path.unlink(missing_ok=True)


def staging(dest):
    return dest.with_name("."+dest.name+".installing")


def remaining(dest, files):
    require(all(k.split("/")[0].lower() != SCRATCH for k in files), "reserved name")
    if os.path.lexists(dest):
        require(inventory(dest) == files, "release collision")
        return 0
    partial = staging(dest)
    present = inventory(partial) if os.path.lexists(partial) else {}
    scratch = 0
    if present.pop(SCRATCH, None):
        info = (partial/SCRATCH).stat()
        if info.st_nlink == 1:
            scratch = min(info.st_size, info.st_blocks*512)
    require(all(files.get(k) == v for k, v in present.items()), "unexpected partial file")
    needed = sum(size+131072 for k, (size, _) in files.items() if k not in present)
    return max(0, needed - min(scratch, max(size for size, _ in files.values())))


def stage(source, dest, files, checkpoint):
    # Each release ID is immutable. A restart may reuse only identical files.
    if dest.exists():
        require(inventory(dest) == files, "release collision")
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
    require(inventory(partial) == files, "incomplete stage")
    for directory in sorted(partial.rglob("*"), reverse=True):
        if directory.is_dir():
            sync_dir(directory)
    sync_dir(partial)
    sync_volume(partial)
    os.rename(partial, dest)
    sync_dir(dest.parent)
    sync_volume(dest.parent)


def retirement_files(root, files):
    if not os.path.lexists(root):
        return None
    present = inventory(root)
    require(all(files.get(k) == v for k, v in present.items()), "changed retirement candidate")
    return present


def retire(root, present, checkpoint):
    if present is None:
        return
    for name in present:
        (root/name).unlink()
        checkpoint("cleanup")
    for directory in sorted(root.rglob("*"), reverse=True):
        directory.rmdir()
    root.rmdir()
    sync_dir(root.parent)
    sync_volume(root.parent)


def install(flash, data, bundle, public, *, accept=False, checkpoint=lambda step: None,
            capacity=lambda path: shutil.disk_usage(path).free):
    meta = verify(bundle, public)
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
        plan = [retirement_files(root, old[key]) for root, key in zip(roots, ("boot", "runtime"))]
        for root, present in zip(roots, plan):
            retire(root, present, checkpoint)
        return
    if active == new:
        return
    require(active == old, "wrong installed base")
    boot, runtime = paths(flash, data, new["release"])
    for dest, key in ((boot, "boot"), (runtime, "runtime")):
        # Allow for directory and cluster overhead on separate filesystems.
        needed = remaining(dest, new[key]) + 4*1024**2
        require(capacity(dest.parent) >= needed, f"insufficient {key} staging capacity")
    checkpoint("preflight")
    stage(bundle/"runtime", runtime, new["runtime"], checkpoint)
    checkpoint("runtime")
    stage(bundle/"boot", boot, new["boot"], checkpoint)
    checkpoint("boot")
    require(validate(boot, runtime) == new and current(flash, data) == old, "stage or base changed")
    checkpoint("verified")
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
    publish(boot/SELECTOR, selector, base["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == base, "reversion failed")


def check_restore_target(flash, data, target):
    """Identify the installed variant even when the kernel or SYSTEM is damaged."""
    check_layout(flash, data)
    boot, runtime = paths(flash, data, target["release"])
    require(boot.is_dir() and not boot.is_symlink(), "missing installed boot tree")
    # A release name alone can match a different USB profile or provider set.
    require(any(os.path.lexists(boot/name) and record(boot/name) == target["boot"][name]
                for name in ("deploy-manifest.tsv", ".complete")), "wrong installed manifest")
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
    plans = []
    for root, key in ((runtime, "runtime"), (boot, "boot")):
        files = target[key]
        present = inventory(root) if os.path.lexists(root) else {}
        require(not any(name.split("/")[0].lower() == SCRATCH for name in files)
                and present.keys() <= files.keys() | {SCRATCH},
                "unexpected installed file")
        # Check directory names too. A FAT case alias must never become a write path.
        directories = {parent for name in files for parent in Path(name).parents}
        require(all(path.relative_to(root) in directories for path in root.rglob("*")
                    if path.is_dir()), "unexpected installed directory")
        changes = [name for name in files if present.get(name) != files[name]]
        needed = sum(files[name][0] + 131072 for name in changes)
        if SCRATCH in present:
            info = (root/SCRATCH).stat()
            if info.st_nlink == 1:
                needed -= min(info.st_size, info.st_blocks*512)
        if changes or (key == "boot" and fix_selector):
            require(capacity(root.parent) >= max(0, needed) + (4 << 20),
                    f"insufficient {key} restoration capacity")
        plans.append((root, key, changes, SCRATCH in present))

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
    publish(boot/SELECTOR, selector, expected["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == expected, "selector repair failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sign", "install", "accept", "repair", "revert", "restore"])
    parser.add_argument("--loader", choices=LOADERS, default=CONTROL,
                        help="independently verified trial loader SHA-256")
    parser.add_argument("--release", help="explicit signed release for external repair")
    parser.add_argument("--boundary-trial", action="store_true")
    for field in ("flash", "data", "bundle", "key"):
        parser.add_argument(field, type=Path)
    a = parser.parse_args()
    CONTRACT["bootloader"] = a.loader
    if a.boundary_trial:
        CONTRACT["boundary_trial"] = True
    if (a.action in ("repair", "restore")) != bool(a.release):
        parser.error("repair and restore require --release")
    if a.action == "sign":
        sign(a.flash, a.data, a.bundle, a.key)
    else:
        if sys.platform == "darwin" and (a.flash.is_mount() or str(a.flash.resolve()).startswith("/Volumes/")):
            parser.error("use disposable directories on macOS, never write BIRD with macOS FAT")
        if a.action == "revert":
            revert(a.flash, a.data, a.bundle, a.key)
        elif a.action == "restore":
            restore(a.flash, a.data, a.bundle, a.key, a.release)
        elif a.action == "repair":
            repair(a.flash, a.data, a.bundle, a.key, a.release)
        else:
            install(a.flash, a.data, a.bundle, a.key, accept=a.action=="accept")
