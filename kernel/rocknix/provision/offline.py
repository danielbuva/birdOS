#!/usr/bin/env python3
"""Signed update rehearsal for layout A. Only operates on offline directory pairs."""
import argparse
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
    for r in rows:
        if r[0] == "file":
            require(len(r) == 5 and r[1] not in expected, "duplicate payload")
            expected[r[1]] = [int(r[3]), r[4]]
    require({"KERNEL", "dtb.img", "bird-initramfs.cpio.gz", "post-flash.sh", "mount-storage.sh",
             "bird/bird-launcher", "bird/bird-device-contract.tsv", SELECTOR} <= expected.keys()
            and expected == {k:v for k,v in files.items() if k not in (manifest, ".complete")},
            "payload inventory mismatch")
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
    old = current(flash, data)
    new = validate(bundle/"boot", bundle/"runtime")
    require(old["release"] != new["release"], "release ID reused")
    body = encode(dict(contract=CONTRACT, base=old, target=new))
    signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key], input=body)
    for name, buf in (("update.json", body), ("update.sig", signature)):
        with (bundle/name).open("xb") as f:
            f.write(buf)


def verify(bundle, public):
    body = regular(bundle/"update.json").read_bytes()
    subprocess.run(["openssl", "dgst", "-sha256", "-verify", public,
                    "-signature", regular(bundle/"update.sig")], input=body,
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    meta = json.loads(body)
    require(meta["contract"] == CONTRACT and body == encode(meta), "incompatible update")
    require(validate(bundle/"boot", bundle/"runtime") == meta["target"], "altered bundle")
    return meta


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(source, target, expected, path):
    # A power cut can leave this reserved file. Never follow it or truncate
    # another inode. The stage and selector each own one scratch name.
    if os.path.lexists(path):
        regular(path).unlink()
    try:
        with path.open("xb") as temp:
            with regular(source).open("rb") as f:
                shutil.copyfileobj(f, temp)
            temp.flush()
            os.fsync(temp.fileno())
        require(record(path) == expected, "failed staged readback")
        os.replace(path, target)
        sync_dir(target.parent)
        if path.parent != target.parent:
            sync_dir(path.parent)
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
        return
    partial = staging(dest)
    partial.mkdir(exist_ok=True)
    sync_dir(partial.parent)
    if os.path.lexists(partial/SCRATCH):
        regular(partial/SCRATCH).unlink()
    for name in sorted(files, key=lambda k: (k == ".complete", k)):
        path = partial/name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            publish(source/name, path, files[name], partial/SCRATCH)
            checkpoint("file")
    require(inventory(partial) == files, "incomplete stage")
    for directory in sorted(partial.rglob("*"), reverse=True):
        if directory.is_dir():
            sync_dir(directory)
    sync_dir(partial)
    os.rename(partial, dest)
    sync_dir(dest.parent)


def retire(root, files, checkpoint):
    if not os.path.lexists(root):
        return
    present = inventory(root)
    require(all(files.get(k) == v for k, v in present.items()), "changed retirement candidate")
    for name in present:
        (root/name).unlink()
        checkpoint("cleanup")
    for directory in sorted(root.rglob("*"), reverse=True):
        directory.rmdir()
    root.rmdir()
    sync_dir(root.parent)


def install(flash, data, bundle, public, *, accept=False, checkpoint=lambda step: None,
            capacity=lambda path: shutil.disk_usage(path).free):
    meta = verify(bundle, public)
    old, new = meta["base"], meta["target"]
    active = current(flash, data)
    require(old["release"].lower() != new["release"].lower(), "same release")
    if accept:
        require(active == new, "new release not active")
        for root, key in zip(paths(flash, data, old["release"]), ("boot", "runtime")):
            retire(root, old[key], checkpoint)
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


def repair(flash, data, bundle, public, release):
    """External A repair only. No release inference, fallback or dev recovery."""
    check_layout(flash, data)
    meta = verify(bundle, public)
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
                return
    publish(boot/SELECTOR, selector, expected["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == expected, "selector repair failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sign", "install", "accept", "repair"])
    parser.add_argument("--release", help="explicit signed release for external repair")
    for field in ("flash", "data", "bundle", "key"):
        parser.add_argument(field, type=Path)
    a = parser.parse_args()
    if (a.action == "repair") != bool(a.release):
        parser.error("only repair requires --release")
    if a.action == "sign":
        sign(a.flash, a.data, a.bundle, a.key)
    else:
        if sys.platform == "darwin" and (a.flash.is_mount() or str(a.flash.resolve()).startswith("/Volumes/")):
            parser.error("use disposable directories on macOS, never write BIRD with macOS FAT")
        if a.action == "repair":
            repair(a.flash, a.data, a.bundle, a.key, a.release)
        else:
            install(a.flash, a.data, a.bundle, a.key, accept=a.action=="accept")
