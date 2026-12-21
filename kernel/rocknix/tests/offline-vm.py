#!/usr/bin/env python3
"""Optional Debian amd64 QEMU lab. Never mount a device or use a real release."""
import argparse
import hashlib
from concurrent.futures import ThreadPoolExecutor
import lzma
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from threading import Timer

HERE = Path(__file__).resolve().parent
PROVISION = HERE.parent/"provision"
sys.path.insert(0, str(PROVISION))
import offline as update

CUTS = ("file", "runtime", "boot", "rename", "activated", "cleanup", "revert", "repair", "restore")
fat_duplicates = runpy.run_path(str(HERE.parents[2]/"bird-card-sync.py"))["fat_duplicates"]


def fixtures(root, tmp, one_build=False):
    fixture = runpy.run_path(str(HERE/"test-offline.py"))["fixture"]
    flash, data, bundle = root/"base/flash", root/"base/data", root/"edge"
    old, runtime = update.paths(flash, data, "v1")
    # Match the current boot contract's file length and allocation geometry.
    # These are inert patterns, not LZ4 frames; no loader executes them.
    kernel_bytes = 10_209_151
    fixture(old, runtime, "v1", ["music"], kernel=b"A" * kernel_bytes)
    (flash/"extlinux").mkdir()
    shutil.copyfile(old/update.SELECTOR, flash/update.SELECTOR)
    (data/"Bird/layout").write_text(update.CONTRACT["layout"] + "\n")
    for path, value in (("Saves/GB/Test.gb/Test.sav", b"game state"),
                        ("Books/my notes.txt", b"user-owned")):
        (data/path).parent.mkdir(parents=True)
        (data/path).write_bytes(value)
    with (data/update.STORAGE).open("xb") as f:
        f.truncate(256 << 20)
        f.seek(1080)
        f.write(b"\x53\xefsettings")
    fixture(bundle/"boot", bundle/"runtime", "v2", ["sys-gb", "sys-gbc"], kernel=b"B" * kernel_bytes)
    # Synthetic, isolated pairings, never a production policy or a trusted asset.
    update.PAIRINGS = {(update.record(b/"KERNEL")[1], update.record(b/"dtb.img")[1],
                        update.record(r/update.SYSTEM)[1])
                       for b, r in ((old, runtime), (bundle/"boot", bundle/"runtime"))}
    (root/"pins").write_bytes(update.encode(sorted(update.PAIRINGS)))
    key = tmp/"private"
    subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True)
    subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", root/"public"], check=True)
    cuts = CUTS
    if one_build:
        base_bundle = tmp/"baseline"
        base_bundle.mkdir()
        shutil.copytree(old, base_bundle/"boot")
        shutil.copytree(runtime, base_bundle/"runtime")
        update.sign_build(base_bundle, key, 1, 0, [update.CONTROL])
        update.sign_build(bundle, key, 2, 1, [update.CONTROL])
        update.publish_description(base_bundle, data, update.verify_build(base_bundle, root/"public"))
        before = update.verify_build(base_bundle, root/"public")
        after = update.verify_build(bundle, root/"public")
        file_cuts = lambda name, count: tuple(f"{name}-{i}" for i in range(1, count+1))
        cuts = ("build-install-preflight", "build-install-runtime", "build-install-boot",
                "build-install-described", "build-install-verified", "build-install-activated",
                "build-revert-rename", "build-revert-complete",
                *file_cuts("build-install-file", len(after["boot"])+len(after["runtime"])),
                *file_cuts("build-accept-cleanup", len(before["boot"])+len(before["runtime"])+2),
                *file_cuts("build-repair-publish", 5))
    else:
        update.sign(flash, data, bundle, key)
    (data/update.STORAGE).unlink()  # Recreate this sparse sentinel, not a real profile, in the guest.
    return cuts


def initramfs(config, tmp):
    root = tmp/"initramfs"
    for name in ("bin", "dev", "proc", "sys", "tmp", "flash", "data"):
        (root/name).mkdir(parents=True)
    cuts = fixtures(root, tmp, config.one_build)
    for name in ("offline.py", "components.py", "layout.py"):
        shutil.copyfile(PROVISION/name, root/name)
    shutil.copyfile(HERE/"offline-vm-guest.py", root/"guest.py")
    shutil.copyfile(PROVISION.parents[2]/"site/catalog.json", root/"catalog.json")
    busybox = shutil.which("busybox")
    update.require(busybox is not None, "install busybox-static for the disposable guest")
    shutil.copy2(busybox, root/"bin/busybox")
    python = Path("/usr/bin/python3").resolve()
    lib = Path("/usr/lib")/python.name
    shutil.copytree(lib, root/lib.relative_to("/"),
                    ignore=shutil.ignore_patterns("__pycache__", "dist-packages", "site-packages", "test", "tests"))
    for exe in (python, Path("/usr/bin/openssl")):
        shutil.copy2(exe, root/"bin"/exe.name)
    for exe in (python, Path("/usr/bin/openssl"), *(lib/"lib-dynload").glob("*.so")):
        deps = subprocess.check_output(["ldd", exe], text=True, env={"PATH": "/usr/bin:/bin"})
        for dep in re.findall(r"(/\S+) \(0x", deps):
            dest = root/dep[1:]
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dep, dest)
    modules = ("virtio_blk", "nls_cp437", "nls_ascii", "nls_iso8859-1", "nls_utf8", "fat", "vfat", "exfat")
    for n, name in enumerate(modules):
        entries = list(config.modules.rglob(name + ".ko*"))
        if not entries:  # Some kernels build the required modules in.
            continue
        source, = entries
        content = source.read_bytes()
        if source.suffix == ".xz":
            content = lzma.decompress(content)
        (root/f"{n}.ko").write_bytes(content)
    init = root/"init"
    init.write_text(f"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s /bin
trap 'echo VM_FAILED; poweroff -f' EXIT
set -e
mount -t proc proc /proc
mount -t sysfs sysfs /sys
for mod in /*.ko; do [ ! -f "$mod" ] || insmod "$mod"; done
mount -t vfat /dev/vda /flash
mount -t exfat /dev/vdb /data
echo
PYTHONHOME=/usr /bin/{python.name} -B -S /guest.py
umount /flash
umount /data
echo VM_OK
trap - EXIT
poweroff -f
""")
    init.chmod(0o755)
    members = b"".join(os.fsencode(f.relative_to(root)) + b"\0" for f in sorted(root.rglob("*")))
    with (tmp/"initrd").open("xb") as archive:
        subprocess.run(["cpio", "--quiet", "-o", "-H", "newc", "--owner=0:0", "-0"],
                       cwd=root, input=members, stdout=archive, check=True)
    return cuts


def boot(config, tmp, disks, action, ram):
    command = ["qemu-system-x86_64", "-nodefaults", "-no-user-config", "-nographic",
               "-machine", "pc,accel=tcg", "-no-reboot", "-nic", "none", "-monitor", "none",
               "-serial", "stdio", "-m", str(ram), "-kernel", config.kernel,
               "-initrd", tmp/"initrd", "-append", "console=ttyS0 quiet panic=1 bird_test=" + action]
    if config.bios:
        command.extend(["-bios", config.bios])
    if config.roms:
        command.extend(["-L", config.roms])
    for disk in disks:
        command.extend(["-drive", f"if=virtio,format=raw,cache=writeback,file={disk}"])
    cutting = action in CUTS or action.startswith("cut-build-")
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as proc:
        timer = Timer(120, proc.kill)
        timer.start()
        log = []
        try:
            for line in proc.stdout:
                log.append(line)
                if cutting and line.strip() == "CUT " + action:
                    proc.kill()
                    proc.wait()
                    return
            if proc.wait() == 0 and not cutting and "VM_OK" in "".join(log).splitlines():
                return next((s.strip() for s in log if s.startswith("ACTIVE ")), "")
            raise RuntimeError(f"guest failed at {action}:\n" + "".join(log[-30:]))
        finally:
            timer.cancel()


def check_cut(disks):
    # Never auto-repair a card. On a second, disposable copy of this known
    # FAT32 image accept only a dirty-bit repair, verified byte for byte.
    flash, data = disks
    update.require(not fat_duplicates(str(flash)), "duplicate FAT short names after power cut")
    subprocess.run(["fsck.exfat", "-n", data], check=True, stdout=subprocess.DEVNULL)
    status = subprocess.run(["fsck.fat", "-n", flash], stdout=subprocess.PIPE)
    if status.returncode == 0:
        return "clean"
    with flash.open("rb") as f:
        prefix = f.read(66)
        update.require(status.returncode == 1 and prefix[65] == 1, "unexpected FAT32 damage")
        expected = hashlib.sha256(prefix[:65] + b"\0")
        for buf in iter(lambda: f.read(1 << 20), b""):
            expected.update(buf)
    checked = flash.with_suffix(".checked")
    subprocess.run(["cp", "--reflink=auto", "--sparse=always", flash, checked], check=True)
    result = subprocess.run(["fsck.fat", "-a", checked], stdout=subprocess.PIPE)
    update.require(result.returncode in (0, 1) and update.record(checked)[1] == expected.hexdigest(),
                   "unhandled FAT32 changes after interruption: " + result.stdout.decode(errors="replace"))
    subprocess.run(["fsck.fat", "-n", checked], check=True, stdout=subprocess.DEVNULL)
    checked.replace(flash)
    return "FAT dirty bit only"


def run(config, tmp):
    cuts = initramfs(config, tmp)
    update.require(all(cut in cuts for cut in config.cut or ()), "unknown cut for selected update model")
    originals = tmp/"flash.img", tmp/"data.img"
    fat = ["mkfs.fat", "-F", "32", "-S", "512", "-s", "2"]
    for disk, size, fmt in zip(originals, (128, 384), (fat, ["mkfs.exfat"])):
        with disk.open("xb") as f:
            f.truncate(size << 20)
        subprocess.run([*fmt, disk], check=True, stdout=subprocess.DEVNULL)
    with originals[0].open("rb") as f:
        f.seek(11)
        update.require(f.read(3) == b"\x00\x02\x02", "unexpected FAT sector or cluster size")
    if config.one_build:
        boot(config, tmp, originals, "seed-build", 512)
        print("PASS initialized signed v1 on FAT32 + exFAT", flush=True)
    else:
        boot(config, tmp, originals, "seed", 512)
        boot(config, tmp, originals, "readonly", 512)
        print("PASS initialized FAT32 + exFAT; both read-only checks", flush=True)

    def trial(case):
        cut, ram = case
        with tempfile.TemporaryDirectory(dir=tmp) as work:
            disks = [Path(work)/p.name for p in originals]
            for src, dst in zip(originals, disks):
                subprocess.run(["cp", "--reflink=auto", "--sparse=always", src, dst], check=True)
            boot(config, tmp, disks, "cut-" + cut if config.one_build else cut, ram)
            status = check_cut(disks)
            if cut == "runtime":
                boot(config, tmp, disks, "boot", ram)
                status += "; second cut: " + check_cut(disks)
            active = boot(config, tmp, disks, "recover-" + cut, ram)
            update.require(not fat_duplicates(str(disks[0])), "duplicate FAT short names after recovery")
            for disk, fsck in zip(disks, ("fsck.fat", "fsck.exfat")):
                subprocess.run([fsck, "-n", disk], check=True, stdout=subprocess.DEVNULL)
            print(f"PASS {cut} {ram}MiB {active}; {status}; retried", flush=True)

    with ThreadPoolExecutor(max_workers=config.jobs) as workers:
        sizes = (512, 1024, 2048)
        cases = [(cut, size) for i, cut in enumerate(config.cut or cuts)
                 for size in (sizes if config.all_ram else (sizes[i % len(sizes)],))]
        list(workers.map(trial, cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("kernel", "modules", "bios", "roms"):
        parser.add_argument("--" + option, type=Path, required=option in ("kernel", "modules"))
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--one-build", action="store_true", help="exercise the one signed build model")
    parser.add_argument("--cut", action="append", help="select a named cut from the chosen model")
    parser.add_argument("--all-ram", action="store_true", help="run each cut at all three guest memory sizes")
    with tempfile.TemporaryDirectory() as temp:
        run(parser.parse_args(), Path(temp))
