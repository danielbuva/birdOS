"""Derive disposable, catalog-free payloads from a verified local build."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from layout import STORAGE

ROOT = Path(__file__).resolve().parents[3]
ROCK = ROOT / "kernel/rocknix"
sys.path.insert(0, str(ROCK))
from storage_seed import digest, ENV


def run(*cmd, **kwargs):
    subprocess.run(cmd, check=True, **kwargs)


def change(file, old, new, count=1):
    text = file.read_text()
    if text.count(old) != count:
        raise ValueError(f"unexpected hook in {file.name}: {old}")
    file.write_text(text.replace(old, new))


def prepare(build, system, seed, work, parts, *, alternate=False):
    if alternate and "inactive" not in parts:
        raise ValueError("only layout C has a second SYSTEM slot")
    rows = [line.split("\t") for line in (build/"deploy-manifest.tsv").read_text().splitlines()]
    release, = [r[1] for r in rows if r[0] == "release"]
    if not re.fullmatch(r"v6\.23-[a-zA-Z0-9-]+", release):
        raise ValueError("expected local versioned release")
    inputs = {"ROCKNIX-SYSTEM": system, "ROCKNIX-STORAGE": seed}
    files = {}
    for row in rows:
        if row[0] == "file":
            path = build/"card"/row[1]
            if ".." in Path(row[1]).parts or Path(row[1]).is_absolute() or row[1] in files:
                raise ValueError("invalid inventory")
            files[row[1]] = path
        elif row[0] == "input" and row[1] in inputs:
            path = inputs.pop(row[1])
        else:
            continue
        if path.is_symlink() or path.stat().st_size != int(row[3]) or digest(path) != row[4]:
            raise ValueError(f"manifest mismatch {row[1]}")
    if inputs or digest(seed) != "579edb6aca2b7e862deab276b18e2566732e3915e771b22454945eaf83bf9b76":
        raise ValueError("clean storage and SYSTEM inputs required")
    boot = work/"boot"
    card = boot/"bird-releases"/release
    for name, src in files.items():
        (card/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, card/name)
    overlay = work/"overlay"
    overlay.mkdir()
    gz = card/"bird-initramfs.cpio.gz"
    run("cpio", "-idm", cwd=overlay, input=subprocess.check_output(["gzip", "-dc", gz]))
    hook, mount = card/"post-flash.sh", card/"mount-storage.sh"
    device = "/dev/mmcblk0p" + str(parts["DATA"].index)
    contract = card/"bird/bird-device-contract.tsv"
    change(hook, "/dev/mmcblk0p6", device, 2)
    change(overlay/"bird-card-update.sh", "/dev/mmcblk0p6", device)
    change(contract, "/dev/mmcblk0p6", device)
    if "SYSTEM" in parts:
        target = "/dev/mmcblk0p" + str(parts["STORAGE"].index)
        change(contract, "/dev/mmcblk0p5", target)
        slot = parts["inactive" if alternate else "SYSTEM"].index
        change(hook, "SYSTEM_SOURCE=$BIRD_DATA_MOUNT/$BIRD_SYSTEM_REL",
               f"SYSTEM_SOURCE=/dev/mmcblk0p{slot}")
        change(hook, "STORAGE_SOURCE=$BIRD_DATA_MOUNT/$BIRD_STORAGE_REL", "STORAGE_SOURCE=" + target)
        for name in ("SYSTEM", "STORAGE"):
            change(hook, f'[ -f "${name}_SOURCE" ]', f'[ -b "${name}_SOURCE" ]')
        change(mount, "/birddata/MUOS/runtime/ROCKNIX-STORAGE", target)
        change(mount, '"loop,rw,noatime"', '"rw,noatime"')
        # The bind target now names a block device, so skip loop setup.
        change(overlay/"init", '"ro,loop" squashfs', '"ro" squashfs')
    else:
        change(contract, "/dev/mmcblk0p5", "/birddata/" + STORAGE)
        change(hook, "MUOS/runtime/ROCKNIX-STORAGE", STORAGE, 2)
        change(mount, "MUOS/runtime/ROCKNIX-STORAGE", STORAGE)
    private = work/"launcher"
    private.mkdir()
    for name in ("bird-launcher.c", "theme.generated.h"):
        shutil.copyfile(ROOT/"launcher"/name, private/name)
    run(sys.executable, ROOT/"generate-device-contract.py", contract, private/"bird-device-contract.h")
    empty = work/"empty"
    empty.mkdir()
    header = private/"catalog.generated.h"
    run(sys.executable, ROOT/"generate-launcher-catalog.py", "--allow-empty",
        "--media-root", empty, "--output", header, empty)
    for variant, output in (("early", overlay/"opt/bird/bird-launcher"), ("final", card/"bird/bird-launcher")):
        run("sh", ROCK/"build-bird-local-binary.sh", "--build", variant+"-launcher",
            "--object", work/(variant+".o"), "--output", output,
            env=dict(ENV, BIRD_LOCAL_LAUNCHER_DIR=str(private)))
    for path in (hook, mount, overlay/"init", overlay/"bird-card-update.sh"):
        run("bash", "-n", path)
    archive = work/"overlay.cpio"
    names = ["."] + sorted("./"+str(p.relative_to(overlay)) for p in overlay.rglob("*"))
    with archive.open("wb") as out:
        run("cpio", "-o", "--format", "newc", "--owner", "0:0", cwd=overlay,
            input=("\n".join(names)+"\n").encode(), stdout=out)
    run(sys.executable, ROOT/"firmware/normalize-newc.py", archive)
    with gz.open("wb") as out:
        run("gzip", "-n", "-9", "-c", archive, stdout=out)
    if gz.stat().st_size > (build/"card"/gz.name).stat().st_size:
        raise ValueError("overlay grew past original")
    for row in rows:
        if row[0] == "file":
            path = card/row[1]
            row[3:5] = [str(path.stat().st_size), digest(path)]
        elif row[0] == "artifact":
            row[3] = digest(header if row[1] == "catalog" else contract)
    manifest = card/"deploy-manifest.tsv"
    manifest.write_text("".join("\t".join(r)+"\n" for r in rows))
    (card/".complete").write_text(digest(manifest)+"\n")
    (boot/"bird").mkdir()
    for name in ("mount-storage.sh", "SYSTEM"):
        (boot/name).touch()
    shutil.copytree(card/"extlinux", boot/"extlinux")
    loader = work/"uboot.bin"
    run(sys.executable, ROOT/"kernel/uboot-fast/build-one-copy.py",
        ROOT/"kernel/work/bird-fixed-xor-pair/fixed-xor-pair.bin", card/"KERNEL", loader)
    return release
