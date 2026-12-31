#!/usr/bin/env python3
"""Assemble a lab image in new regular files only. No raw device access."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import types

from FATtools import Volume, mkfat

import growable
from layout import geometry, tables, STORAGE, LEGACY_STORAGE, BOOT_MIB, TRIAL_BOOT_MIB
from payload import prepare, stage_source_loader, ROOT, run, ENV, digest

MB = 1 << 20

# FATtools takes the first 256 upper-case pairs from the host's code page, which
# makes the card depend on the build machine and pairs é with Ú. Use Unicode.
mkfat.locale = types.SimpleNamespace(getpreferredencoding=lambda *_: "iso8859_1")


def linux(work, script):
    run("docker", "run", "--rm", "--network", "none", "-v", f"{work}:/work",
        "-w", "/work", "bird-local-fs-check:1", "sh", "-ec", script)


class DataImage:
    """FATtools stream limited to one freshly created sparse file."""
    mode = "r+b"
    mbr = None

    def __init__(self, stream, size):
        self.stream = stream
        self.size = stream.truncate(size)
        self.end = 0

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def read(self, n):
        return bytearray(self.stream.read(n))

    def write(self, buf):
        self.end = max(self.end, self.tell()+len(buf))
        if self.end > self.size:
            raise ValueError("exFAT overflow")
        return self.stream.write(buf)


def fill(volume, tree, verify=False):
    paths = sorted(tree.iterdir())
    if verify and sorted(volume.listdir()) != [path.name for path in paths]:
        raise ValueError("exFAT directory inventory differs from staging")
    for path in paths:
        if path.is_symlink():
            raise ValueError("invalid staging link")
        if path.is_dir():
            sub = volume.opendir(path.name) if verify else volume.mkdir(path.name)
            if not sub:
                raise ValueError(path)
            fill(sub, path, verify)
        elif verify:
            handle = volume.open(path.name)
            h = hashlib.sha256()
            while chunk := handle.read(MB):
                h.update(chunk)
            if h.hexdigest() != digest(path):
                raise ValueError(f"exFAT readback failed for {path}")
            handle.close()
        else:
            handle = volume.create(path.name)
            with path.open("rb") as src:
                while chunk := src.read(MB):
                    handle.write(chunk)
            handle.close()


def exfat(work, data, grow=False):
    with (work/"data.img").open("x+b") as f:
        # A growable volume is formatted for the largest card, then cut to size.
        disk = DataImage(f, (max(growable.LARGEST, data.length) if grow else data.length)*512)
        if mkfat.exfat_mkfs(disk, disk.size, params={"wanted_cluster": growable.CLUSTER} if grow else {}):
            raise ValueError("cannot format DATA")
        root = Volume.openvolume(disk)
        root.label("BIRD-DATA")
        fill(root, work/"data")
        root.close()
        # Set the actual partition offset in both copies of the boot region.
        disk.seek(0)
        block = disk.read(11*512)
        struct.pack_into("<Q", block, 64, data.start)
        checksum = 0
        for i, byte in enumerate(block):
            if i not in (106, 107, 112):
                checksum = ((checksum >> 1) + ((checksum & 1) << 31) + byte) & 0xffffffff
        disk.seek(0)
        disk.write((block + struct.pack("<I", checksum)*128)*2)
        root = Volume.openvolume(disk)
        if root.label() != "BIRD-DATA":
            raise ValueError("wrong volume label")
        fill(root, work/"data", True)
        root.close()
        end = (disk.end+MB-1)//MB*MB
    if grow:
        growable.cut(work/"data.img", data.length)
    return end


def transfer(image, sector, src, size):
    start = sector*512
    image.seek(start)
    expected = hashlib.sha256()
    with src.open("rb") as source:
        left = size
        while left:
            data = source.read(min(left, MB))
            if not data:
                raise ValueError("short source")
            image.write(data)
            expected.update(data)
            left -= len(data)
    image.seek(start)
    actual = hashlib.sha256()
    for offset in range(0, size, MB):
        actual.update(image.read(min(MB, size-offset)))
    if expected.digest() != actual.digest():
        raise ValueError("image readback failed")


def game_folders():
    """Every folder the menu reads, so nobody has to type a name."""
    spec = importlib.util.spec_from_file_location("catalog", ROOT/"generate-launcher-catalog.py")
    catalog = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(catalog)
    return ["ROMS/"+system.directory for system in catalog.SYSTEMS]


def empty_data(work, layout):
    data = work/"data"
    for folder in ("Bird/log", "Bird/state", "Bird/runtime", "ROMS/bios",
                   "ROMS/Ports", "ROMS/savestates", "ROMS/screenshots", "Saves", "States",
                   "MEDIA/LISTEN", "MEDIA/READ", "MEDIA/WATCH", *game_folders()):
        (data/folder).mkdir(parents=True, exist_ok=True)
    (data/"Bird/namespace-v1.tsv").write_text("revision\tbird-canonical-namespace-v1\nstate\tcommitted\n")
    (data/"Bird/layout").write_text(f"bird-layout-v1-{layout}\n")
    if layout != "control":
        (data/"Bird/state/save-profile").write_text("bird-saves-v1\n")
    return data


# The clean first-boot storage of our own system (tools/system). The older
# ROCKNIX release chain has its own seed in payload.prepare.
SOURCE_SEED = "5abb9fca7fde0d7f95219822f2a2112784fcb9c260714872d3d49e7b7afe5980"


# Bird/apps/installed.tsv before the page writes it: spaces and a newline
# (card_parts.py, docs/CHOICES.md).
APPS_LIST_BYTES = 8192


def early_is_good(package, app, build_keys):
    """What themes.py will ask of a theme on the handheld: the list of what starts
    early is signed by a key of the build and fits this version."""
    import themes
    with tempfile.TemporaryDirectory(prefix="birdtheme-") as tmp:
        folder = Path(tmp)/"app"
        subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-d", folder, package],
                       check=True, stdout=subprocess.DEVNULL)
        themes.early(folder, app["id"], app["number"], build_keys)


def put_apps(packages, apps_keys, build_keys, data):
    """Every package the page may offer, into Bird/apps of the image. Only what
    the build itself would accept: signed by one of its apps keys."""
    spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    if not apps_keys.is_file():
        raise ValueError("this build has no apps key, so it takes no package")
    found = sorted(packages.glob("*.birdapp"))
    if not found:
        raise ValueError(f"no package in {packages}")
    seen = set()
    (data/"Bird/apps").mkdir(exist_ok=True)
    for package in found:
        app = tool.read(package, apps_keys)
        if package.name != f"{app['id']}-{app['number']}.birdapp" or app["id"] in seen:
            raise ValueError(f"unexpected {package.name}")
        seen.add(app["id"])
        if "menu" in app:
            early_is_good(package, app, build_keys)
        shutil.copyfile(package, data/"Bird/apps"/package.name)
    (data/"Bird/apps/installed.tsv").write_bytes(b" "*(APPS_LIST_BYTES-1) + b"\n")


def stage_signed(bundle, public, seed, loader, loader_sha, start, work, data, apps=None):
    """Lay out a signed one-build bundle exactly as the updater would leave it."""
    import device_model
    import offline
    device_model.adopt(offline, os.environ.get("BIRD_DEVICE"))
    desc = offline.verify_build(bundle, public)
    if digest(seed) != SOURCE_SEED:
        raise ValueError("clean source storage required")
    if loader_sha != offline.LOADER:
        raise ValueError("a signed build takes the one supported loader")
    boot, release = work/"boot", desc["release"]
    tree, runtime = offline.paths(boot, data, release)
    shutil.copytree(bundle/"boot", tree)
    shutil.copytree(bundle/"runtime", runtime)
    offline.panel_on_card(boot, offline.regular(tree/offline.SELECTOR).read_bytes())
    shutil.copytree(tree/"extlinux", boot/"extlinux")
    (boot/"bird").mkdir()
    for name in ("mount-storage.sh", "SYSTEM"):
        (boot/name).touch()
    for source, target in zip(offline.BUILD_MEMBERS, offline.described(data, release)):
        shutil.copyfile(bundle/source, target)
    shutil.copyfile(seed, data/STORAGE)
    # A new card: its first menu opens the welcome (apps/welcome/README.md).
    (data/"Bird/state/welcome").write_text("1\n")
    if "packs" in desc:
        # card_parts.py cuts the image at these files and the page fills
        # them in (docs/CHOICES.md). Blank, the card keeps every part.
        for name, size in ((offline.CHOICES, 4096), ("Bird/state/home-tiles", 128), ("Bird/state/language", 16),
                           ("Bird/state/testers", 512),
                           *((f"Bird/state/{name}", 16) for name in ("home-style", "button-layout", "button-style"))):
            (data/name).write_bytes(b" "*(size-1) + b"\n")
        # The first start gives the start's menu the chosen Home, so the next
        # one shows it in its first picture (docs/MENU.md).
        (data/"Bird/state/home-retry").write_bytes(b"0\n")
        # Every released menu language, for the page to leave out what isn't chosen.
        subprocess.run([sys.executable, "-B", Path(__file__).resolve().parents[3]/"generate-launcher-menu.py",
                        "--languages", data/"Bird/languages"], check=True)
    if apps:
        if "packs" not in desc:
            raise ValueError("only a build in parts is cut for the page, so only it takes apps")
        put_apps(apps, tree/"update/apps.pubs", tree/"update/trust.pubs", data)
        # The look to start with, when the page is asked for one.
        (data/"Bird/state/start-look").write_bytes(b" "*31 + b"\n")
    stage_source_loader(loader, loader_sha, work/"uboot.bin", start)
    if offline.installed_build(boot, data, public) != desc:
        raise ValueError("staged build differs from its signed description")
    return release


def assemble(args, work):
    parts = geometry(args.layout, args.sectors, boot_mib=args.boot_mib)
    if args.signed:
        data = empty_data(work, args.layout)
        release = stage_signed(args.build, args.signed, args.storage, args.fresh_loader,
                               args.loader_sha256, parts["BIRD"].start, work, data, getattr(args, "apps", None))
        if args.growable:
            shutil.copyfile(args.growable, work/"boot/bird-grow")
        size = assemble_files(work, parts, args.output, host_fs=args.host_fs, grow=bool(args.growable))
        print("Verified", args.layout, release, "populated prefix", size, "bytes", flush=True)
        return
    seed = args.storage
    system = args.system
    fresh_loader = (args.fresh_loader, args.loader_sha256) if args.fresh_loader else None
    release = prepare(args.build, system, seed, work, parts, providers=args.providers,
                      fresh_loader=fresh_loader, rescue_key=args.rescue_key)
    data = empty_data(work, args.layout)
    if args.growable:
        shutil.copyfile(args.growable, work/"boot/bird-grow")
    if args.usb_public_key:
        key = args.usb_public_key.read_bytes()
        if not key.startswith(b"ssh-ed25519 ") or len(key.splitlines()) != 1:
            raise ValueError("expected a single developer public key")
        (data/"Bird/dev").mkdir()
        (data/"Bird/dev/authorized_keys").write_bytes(key)
        if args.usb_slot:
            (data/"Bird/dev/usb-slot").write_text(f"{args.usb_slot}\n")
    if args.game:
        if args.game.suffix.lower() != ".gb":
            raise ValueError("expected an uncompressed GB test game")
        (data/"ROMS/GB").mkdir(exist_ok=True)
        shutil.copyfile(args.game, data/"ROMS/GB"/args.game.name)
        run(sys.executable, ROOT/"bird-library-index.py", "--no-normalize", data)
    if args.layout in ("A", "control"):
        runtime = data/"Bird/runtime"/release
        if args.providers:
            shutil.copytree(args.providers/"selection", runtime, symlinks=True)
            system = args.providers/"SYSTEM"
        else:
            runtime.mkdir()
        shutil.copyfile(system, runtime/"ROCKNIX-SYSTEM")
        if args.layout == "control":
            (data/LEGACY_STORAGE).parent.mkdir(parents=True)
            shutil.copyfile(seed, data/LEGACY_STORAGE)
            for file in ("post-flash.sh", "mount-storage.sh", "bird/bird-device-contract.tsv"):
                if digest(work/"boot/bird-releases"/release/file) != digest(args.build/"card"/file):
                    raise ValueError(f"control changed {file}")
        else:
            shutil.copyfile(seed, data/STORAGE)
            from offline import current
            current(work/"boot", data)
    else:
        if system.stat().st_size > parts["SYSTEM"].length*512:
            raise ValueError("SYSTEM does not fit")
        if args.layout == "C":
            seed = work/"storage.ext4"
            shutil.copyfile(args.storage, seed)
            with seed.open("r+b") as f:
                f.truncate(parts["STORAGE"].length*512)
            run("e2fsck", "-fp", seed, env=ENV)
            run("resize2fs", seed, env=ENV)
            run("e2fsck", "-fn", seed, env=ENV)
    size = assemble_files(work, parts, args.output, system=system, seed=seed, host_fs=args.host_fs,
                          grow=bool(args.growable))
    print("Verified", args.layout, release, "populated prefix", size, "bytes", flush=True)


def boot_copies(boot):
    """The lines that fill BIRD. mcopy -s takes the files as the computer lists them, but where they lie counts: offline.laid()."""
    import offline
    lines = []
    for top, folders, files in os.walk(boot):
        folders.sort()
        here = Path(top).relative_to(boot)
        if files:
            lines.append(shlex.join(["mcopy", "-i", "boot.img", *(str("boot"/here/name) for name in offline.laid(files)), "::/" if here == Path() else f"::/{here}"]))
        lines += [shlex.join(["mmd", "-i", "boot.img", f"::/{here/name}"]) for name in folders]
    return "\n        ".join(lines)


def assemble_files(work, parts, output, *, system=None, seed=None, expected_prefix=None,
                   host_fs=False, grow=False):
    """Format and check both staged trees before linking the new sparse file."""
    bird, data = parts["BIRD"], parts["DATA"]
    loader = work/"uboot.bin"
    if loader.is_symlink() or not loader.is_file():
        raise ValueError("loader is not a regular staged file")
    loader_size = loader.stat().st_size
    if not 0 < loader_size <= (bird.start - 16)*512:
        raise ValueError("loader does not fit before BIRD")

    def check(script):
        if host_fs:
            # These same checkers read only ordinary files under work.
            run("sh", "-ec", script, cwd=work, env=ENV)
        else:
            linux(work, script)

    end = exfat(work, data, grow)
    check(f"""
        mformat -i boot.img -C -T {bird.length} -F -c 2 -H {bird.start} -v BIRD ::
        {boot_copies(work/"boot")}
        fsck.fat -n boot.img
        mkdir verify
        mcopy -i boot.img -s '::*' verify/
        diff -r boot verify
        fsck.exfat -n data.img
    """)
    target = work/"card.img"
    with target.open("x+b") as image:
        image.truncate((data.start + data.length)*512)
        for sector, block in tables(parts):
            image.seek(512*sector)
            image.write(block)
        transfer(image, 16, loader, loader_size)
        transfer(image, bird.start, work/"boot.img", bird.length*512)
        if "SYSTEM" in parts:
            transfer(image, parts["SYSTEM"].start, system, system.stat().st_size)
            transfer(image, parts["STORAGE"].start, seed, seed.stat().st_size)
        transfer(image, parts["DATA"].start, work/"data.img", end)
        size = image.tell()
        if expected_prefix is not None:
            image.seek(0)
            if image.read(bird.start*512) != expected_prefix:
                raise ValueError("assembled loader prefix differs from the capture")
        image.flush()
        os.fsync(image.fileno())
    run("clang", "-DBIRD_FAT_CHECK_HOST", ROOT/"launcher/bird-fat-check.c", "-o", work/"fat-check")
    run(work/"fat-check", target)
    check("sfdisk --verify card.img && sfdisk -l card.img")
    if expected_prefix is not None:
        target.chmod(0o600)
    os.link(target, output)
    return size


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", choices=("A", "B", "C", "control"))
    p.add_argument("sectors", type=int)
    for field in ("build", "system", "storage", "output"):
        p.add_argument(field, type=Path)
    p.add_argument("--usb-public-key", type=Path)
    p.add_argument("--rescue-key", type=Path, metavar="PUBLIC_KEYS",
                   help="add the rescue tool, trusting the release and spare keys in this PEM file")
    p.add_argument("--fresh-loader", type=Path,
                   help="experimental: explicitly selected standalone loader, not a unit capture")
    p.add_argument("--loader-sha256", help="required digest for --fresh-loader")
    p.add_argument("--host-fs", action="store_true", help="run Linux file checkers directly, without Docker")
    p.add_argument("--providers", type=Path, help="verified split.py output for layout A")
    p.add_argument("--game", type=Path)
    p.add_argument("--usb-slot", type=int, choices=range(10), default=0)
    p.add_argument("--boot-mib", type=int, choices=(BOOT_MIB, TRIAL_BOOT_MIB),
                   help="FAT32 capacity for a new image (larger trial is layout A only)")
    p.add_argument("--growable", type=Path, metavar="BIRD_GROW",
                   help="built bird-grow: a layout A image that fills any larger card on its first start")
    p.add_argument("--signed", type=Path, metavar="PUBLIC",
                   help="build is a signed one-build bundle: verify it with these keys (SYSTEM comes from it)")
    p.add_argument("--apps", type=Path, metavar="DIRECTORY",
                   help="with --signed: put these packages in Bird/apps for the page to offer (card-themes.py)")
    args = p.parse_args()
    if args.apps and not args.signed:
        p.error("--apps needs --signed")
    if args.signed and (args.layout != "A" or not args.fresh_loader or args.providers or args.rescue_key
                        or args.usb_public_key or args.game):
        p.error("--signed takes layout A and --fresh-loader, and nothing that would change the build")
    if bool(args.fresh_loader) != bool(args.loader_sha256):
        p.error("--fresh-loader and --loader-sha256 must be used together")
    if args.fresh_loader and (args.usb_public_key or args.usb_slot or args.game):
        p.error("a fresh-loader image cannot inject a unit slot, keys or a game")
    if args.fresh_loader and args.boot_mib is None:
        p.error("--fresh-loader requires an explicit --boot-mib")
    if args.boot_mib is None:
        args.boot_mib = BOOT_MIB
    if args.growable and args.layout != "A":
        p.error("--growable supports layout A only")
    if args.growable and (args.usb_public_key or args.game):
        p.error("a growable image is for other people: no developer key, no game")
    if args.usb_slot and not args.usb_public_key:
        p.error("--usb-slot requires --usb-public-key")
    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as directory:
        assemble(args, Path(directory))
