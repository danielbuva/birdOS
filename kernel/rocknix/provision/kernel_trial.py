"""Derive a disposable second kernel build from the signed full-to-packs1 fixture."""
import argparse
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import offline as update

FULL = "v6.23-full"
TRIAL = "v6.23-slab"


def replace(data, count, name=TRIAL):
    # Equal-length IDs keep newc entry sizes and alignment unchanged.
    if len(name) != len(FULL) or data.count(FULL.encode()) != count or name.encode() in data:
        raise ValueError("unexpected release binding")
    return data.replace(FULL.encode(), name.encode())


def prepare(flash, data, bundle, public, build, out, *, boundary_frame=None):
    """No card access. Only create a fresh unsigned directory for local signing."""
    edge = update.verify(bundle, public)
    base = update.current(flash, data)
    update.require(base == edge["base"] and base["release"] == FULL
                   and edge["target"]["release"] == "v6.23-packs1", "wrong signed fixture")
    name = "v6.23-size" if boundary_frame else TRIAL
    kernel = build/"KERNEL.lz4"
    dtb = build/"sun50i-h700-anbernic-rg34xx-sp.dtb"
    modules = build/"modules.tar.xz"
    for path, expected in ((kernel, update.SLAB), (dtb, update.BOARD_DTB),
                           (build/"rocknix-singleadc-joypad.ko",
                            "acae74c4b940616a05d76243eef128223a1a46da780fcb1ed1b11281555ab6ce"),
                           (build/"Module.symvers",
                            "157849db7fc702c132bbeffe0eb57565ed6ec1b1e8fa670cd001f7f404bd121f"),
                           (modules, "c84214ba6aceaccb8048b7f1cfac5d8edb623931e7cba1bb254176223f97fd1c")):
        update.require(update.record(path)[1] == expected, "wrong slab build input")
    update.require((build/"kernel.release").read_text().strip() == update.CONTRACT["modules"],
                   "module ABI changed")
    if boundary_frame:
        update.require(update.record(boundary_frame) == [62 << 20, update.LIMIT_SLAB],
                       "wrong boundary frame")
        kernel = boundary_frame
    out.mkdir()
    src, runtime = update.paths(flash, data, FULL)
    boot = out/"boot"
    shutil.copytree(src, boot)
    shutil.copytree(runtime, out/"runtime")
    shutil.copyfile(kernel, boot/"KERNEL")
    shutil.copyfile(dtb, boot/"dtb.img")
    for member, count in ((update.SELECTOR, 4), ("bird/supervisor.sh", 1)):
        path = boot/member
        path.write_bytes(replace(path.read_bytes(), count, name))
    overlay = boot/"bird-initramfs.cpio.gz"
    raw = replace(gzip.decompress(overlay.read_bytes()), 1, name)
    overlay.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))

    manifest = boot/"deploy-manifest.tsv"
    rows = [line.split("\t") for line in replace(manifest.read_bytes(), 1, name).decode().splitlines()]
    for row in rows:
        if row[0] == "file":
            row[3:5] = map(str, update.record(boot/row[1]))
        elif row[0] == "input" and row[1] in ("KERNEL", "dtb.img"):
            row[3:5] = map(str, update.record(boot/row[1]))
            flavor = "slab-limit" if boundary_frame else "slab"
            row[5] = f"bird-layout-A-trial:{flavor}:linux-7.0.11:" + row[1]
    # The optional production prescan authority cannot describe this derivative.
    rows = [row for row in rows if row[:2] != ["input", "source-kernel-trim1-lz4.tsv"]]
    manifest.write_text("".join("\t".join(row)+"\n" for row in rows))
    (boot/".complete").write_text(update.record(manifest)[1]+"\n")
    return name


def validate(out, name):
    result = update.validate(out/"boot", out/"runtime")
    update.require(result["release"] == name, "wrong trial selector")
    return result


def round_trip(flash, data, bundle, public, build, out, loader, boundary_frame=None):
    """Sign and rehearse both directions in private disposable directories."""
    out.mkdir()
    outbound, homeward = out/"outbound", out/"homeward"
    update.require(not boundary_frame or loader != update.CONTROL, "boundary frame exceeds control")
    name = prepare(flash, data, bundle, public, build, outbound, boundary_frame=boundary_frame)
    original = update.verify(bundle, public)["target"]
    for subdir in ("boot", "runtime"):
        shutil.copytree(bundle/subdir, homeward/subdir)
    trust = out/"trust.pub"
    with tempfile.TemporaryDirectory(dir=out) as directory:
        work = Path(directory)
        key = work/"private"
        subprocess.run(["openssl", "genrsa", "-out", key, "3072"], check=True)
        subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", trust], check=True)
        fat, user = work/"flash", work/"data"
        boot, runtime = update.paths(fat, user, original["release"])
        shutil.copytree(homeward/"boot", boot)
        shutil.copytree(homeward/"runtime", runtime)
        (fat/"extlinux").mkdir()
        shutil.copyfile(boot/update.SELECTOR, fat/update.SELECTOR)
        for path in (update.STORAGE, "Bird/layout"):
            shutil.copyfile(data/path, user/path)
        # The original authority above always uses the control digest.
        # Re-sign only the two new edges for the chosen trial loader.
        previous = update.CONTRACT.copy()
        try:
            update.CONTRACT["bootloader"] = loader
            if boundary_frame:
                update.CONTRACT["boundary_trial"] = True
            trial = validate(outbound, name)
            for component, path in (("boot", "KERNEL"), ("boot", "dtb.img"),
                                    ("boot", "bird-initramfs.cpio.gz"), ("runtime", update.SYSTEM)):
                update.require(original[component][path] != trial[component][path], "component unchanged")
            for edge, target in ((outbound, trial), (homeward, original)):
                update.sign(fat, user, edge, key)
                update.install(fat, user, edge, trust)
                update.require(update.current(fat, user) == target, "wrong trial activation")
                update.require(update.validate(boot, runtime) == original, "original changed")
            update.install(fat, user, homeward, trust, accept=True)
            update.require(update.current(fat, user) == original, "wrong final release")
        finally:
            update.CONTRACT.clear()
            update.CONTRACT.update(previous)
    return trial


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round-trip", metavar="LOADER_SHA256", choices=update.LOADERS)
    parser.add_argument("--boundary-frame", type=Path)
    for arg in ("flash", "data", "bundle", "public", "build", "out"):
        parser.add_argument(arg, type=Path)
    args = vars(parser.parse_args())
    loader = args.pop("round_trip")
    if args["boundary_frame"] and not loader:
        parser.error("--boundary-frame requires a separately signed round trip")
    result = round_trip(**args, loader=loader) if loader else validate(args["out"], prepare(**args))
    print(result["boot"][".complete"])
