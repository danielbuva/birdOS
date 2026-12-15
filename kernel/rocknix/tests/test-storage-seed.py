#!/usr/bin/env python3
"""Exercise the real ext4 allocator, including failed writes."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage_seed as seed

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--sources", type=Path, help="verify seed only, from the locked public archives")
args = parser.parse_args()
if not __debug__:
    parser.error("run with Python assertions enabled")
tools = ("mke2fs", "debugfs", "e2fsck")
available = all(shutil.which(tool, path=seed.ENV["PATH"]) for tool in tools)
if args.sources and not available:
    parser.error("mke2fs, debugfs and e2fsck required")
if not args.sources and (not seed.TREE.is_dir() or not available):
    print("SKIP: pinned ROCKNIX defaults and e2fsprogs required")
    sys.exit(77)


def source_defaults(inputs, tree):
    """Independent replay of the config subset of tools/system/console.sh."""
    lock = seed.HERE.parents[1] / "tools/system/sources"
    digests = {name: digest for digest, name, _ in map(str.split, lock.read_text().splitlines())}
    for name in ("patches.tgz", "hotkey.tgz", "hiscore.dat"):
        source = inputs / name
        if source.is_symlink() or not source.is_file() or seed.digest(source) != digests[name]:
            raise SystemExit(f"missing or changed seed input: {name}")
    board = {
        "rocknix/config/system/configs/system.cfg": "system/configs/system.cfg",
        "rocknix/config/system/configs/tz": "system/configs/tz",
        "multimedia/mpv/config/input.conf": "mpv/input.conf",
        "emulators/libretro/flycast-lr/config/Flycast.opt": "retroarch/Flycast.opt",
        "emulators/libretro/beetle-supafaust-lr/config/Supafaust.opt": "retroarch/Supafaust.opt",
        "emulators/libretro/parallel-n64-lr/config/ParaLLEl N64.opt": "retroarch/ParaLLEl N64.opt",
    }
    for name in ("retroarch.cfg", "retroarch-core-options.cfg", "retroarch32bit-append.cfg",
                 "retroarch64bit-append.cfg", "TATE-MAME 2003-Plus.rmp"):
        board["emulators/libretro/retroarch/sources/H700/" + name] = "retroarch/" + name
    config = tree / "usr/config"
    # Read only regular file bodies. No archive-chosen destinations or scripts.
    for archive, wanted in (
            ("patches.tgz", {"projects/ROCKNIX/packages/" + k: v for k, v in board.items()}),
            ("hotkey.tgz", {"configs/default.gptk": "gptokeyb/default.gptk"})):
        with tarfile.open(inputs / archive, "r|gz") as source:
            for item in source:
                dest = wanted.get(item.name.partition("/")[2])
                if not dest:
                    continue
                if not item.isfile():
                    raise ValueError(f"not a regular default: {dest}")
                data = source.extractfile(item).read()
                if dest == "system/configs/system.cfg":
                    data = data.replace(b"@DEVICENAME@", b"H700")
                output = config / dest
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("xb") as f:
                    f.write(data)
    scores = config / "retroarch/savefiles/mame/hi/hiscore.dat"
    scores.parent.mkdir(parents=True)
    shutil.copyfile(inputs / "hiscore.dat", scores)


def debug(image, commands):
    return subprocess.run(["debugfs", "-w", "-f", "-", str(image)], env=seed.ENV,
                          input=commands, capture_output=True, text=True, check=True)


def check_exhaustion(blocks, inodes):
    debug(blocks, "write /dev/null /growth\nfallocate /growth 0 60100\n")
    assert seed.usage(blocks)["bytes_available"] < seed.MIB
    # Near-full still has 63 blocks. Force a real allocation failure too.
    failed = debug(blocks, "fallocate /growth 60101 60356\n")
    assert "allocate block" in failed.stderr and not seed.usage(blocks)["bytes_available"]
    failed = debug(inodes, "".join(f"write /dev/null /file{i}\n" for i in range(16314)))
    assert "allocate inode" in failed.stderr and not seed.usage(inodes)["inodes_free"]
    for image, reason in ((blocks, "blocks"), (inodes, "inodes")):
        try:
            seed.check_budget(seed.usage(image))
        except ValueError as e:
            assert reason in str(e)
        else:
            raise AssertionError("accepted exhausted filesystem")
        assert debug(image, "cat /.bird-storage\n").stdout.endswith("bird-storage-v1\n")
        subprocess.run(["e2fsck", "-fn", image], env=seed.ENV, check=True,
                       stdout=subprocess.DEVNULL)


with tempfile.TemporaryDirectory() as d:
    a, b = Path(d)/"blocks", Path(d)/"inodes"
    tree = seed.TREE
    if args.sources:
        tree = Path(d) / "source"
        source_defaults(args.sources, tree)
    with patch.dict(seed.ENV):
        seed.ENV.pop("SOURCE_DATE_EPOCH", None)
        seed.build(a, tree)
    with patch.dict(seed.ENV, SOURCE_DATE_EPOCH="1794939800"):
        if args.sources:
            # Noble's ext4 defaults omit metadata_csum_seed and orphan_file.
            config = Path(d) / "mke2fs.conf"
            config.write_text("""[defaults]
    base_features = sparse_super,large_file,filetype,resize_inode,dir_index,ext_attr
    default_mntopts = acl,user_xattr
    enable_periodic_fsck = 0
[fs_types]
    ext4 = {
        features = has_journal,extent,huge_file,flex_bg,metadata_csum,64bit,dir_nlink,extra_isize
    }
    small = {
        inode_ratio = 4096
    }
""")
            seed.ENV["MKE2FS_CONFIG"] = str(config)
        seed.build(b, tree)
    digest = seed.digest(a)
    if digest != seed.digest(b):
        raise SystemExit("seed depends on ambient build inputs")
    if "STORAGE_SHA=" + digest not in (seed.HERE/"build-stock-root-compat.sh").read_text().splitlines():
        raise SystemExit(f"unexpected seed {digest}; check e2fsprogs and mke2fs.conf, never repin automatically")
    assert a.stat().st_size == seed.SIZE
    assert seed.usage(a)["bytes_used"] < 24 * seed.MIB
    defaults = seed.defaults(tree)
    for name, data in defaults.items():
        assert subprocess.check_output(["debugfs", "-R", f'cat "/{name}"', a],
                                       env=seed.ENV, stderr=subprocess.DEVNULL) == data
    cfg = defaults[".config/system/configs/system.cfg"]
    assert b"password" not in cfg and b"system.suspendmode=off\n" in cfg
    assert "Mode:  0000" in subprocess.check_output(
        ["debugfs", "-R", "stat /.cache/shadow", a], env=seed.ENV, stderr=subprocess.DEVNULL, text=True)
    assert defaults[".cache/shadow"] == b"root:*:1:0:99999:7:::\n"
    for name in (".cache/systemd-machine-id", ".config/syncthing",
                 ".config/PortMaster", ".config/ppsspp", ".config/drastic", ".ssh/authorized_keys"):
        status = subprocess.run(["debugfs", "-R", f"stat /{name}", a], env=seed.ENV,
                                capture_output=True, text=True, check=True)
        assert "not found" in status.stderr
    if args.sources:
        initial = seed.usage(a)
        check_exhaustion(a, b)
        print("Source defaults, two fresh seeds, readback and space checks:", digest, initial)
        sys.exit(0)  # No preassembled SYSTEM, imported providers or captured state.
    # Exercise the upstream merge with a dummy password and a service
    # account. Keep the fixture independent of any real account database.
    cache = Path(d)/"cache"
    dest = Path(d)/"state"
    cache.mkdir()
    dest.mkdir()
    (cache/"shadow").write_text("root:fixture:1:0:99999:7:::\nnobody:*:1:0:99999:7:::\n")
    (dest/"shadow").write_bytes(defaults[".cache/shadow"])
    setup = (seed.TREE/"usr/bin/usercache-setup").read_text()
    setup = setup.replace("/usr/cache", "cache").replace("/storage/.cache", "state")
    subprocess.run(["bash", "-c", setup], cwd=d, check=True, capture_output=True)
    (dest/"shadow").chmod(0o600)
    assert (dest/"shadow").read_bytes() == b"root:*:1:0:99999:7:::\nnobody:*:1:0:99999:7:::\n"
    # Both first-use trees together, including per-file rounding and directories.
    paths = [p for app in ("ppsspp", "drastic") for p in (seed.TREE/"usr/config"/app).rglob("*")]
    footprint = sum(max(1, (p.lstat().st_size+4095)//4096)*4096 for p in paths)
    assert footprint < 80 * seed.MIB and len(paths) < 2048
    print("first use", footprint, len(paths))
    # Populate another real ext4 fixture. Include both providers at once
    # plus 24 MiB of allocated cache and 1024 additional small-file inodes.
    configured = Path(d)/"configured"
    shutil.copyfile(a, configured)
    commands = ["mkdir /.config/ppsspp", "mkdir /.config/drastic"]
    for path in sorted(paths):
        rel = path.relative_to(seed.TREE/"usr/config")
        assert not any(c in str(path) for c in ('"', '\n', '\r', '\\'))
        target = f'"/.config/{rel}"'
        if path.is_symlink():
            assert str(path.readlink()) == "NotoSansJP-Regular.ttf"
            commands.append(f"symlink {target} NotoSansJP-Regular.ttf")
        elif path.is_dir():
            commands.append("mkdir "+target)
        else:
            commands.append(f'write "{path}" {target}')
    commands += ["write /dev/null /cache-growth", "fallocate /cache-growth 0 6143"]
    commands.extend(f"write /dev/null /.cache/test-{i}" for i in range(1024))
    assert not debug(configured, "\n".join(commands)+"\n").stderr.splitlines()[1:]
    subprocess.run(["e2fsck", "-fn", configured], env=seed.ENV, check=True,
                   stdout=subprocess.DEVNULL)
    stats = seed.usage(configured)
    assert stats["bytes_available"] >= seed.SIZE//2 and stats["inodes_free"] >= 8192
    assert stats["bytes_used"] > 95*seed.MIB and stats["inodes_used"] > 1300
    print("configured", stats)
    import storage_migrate
    subprocess.run(["sh", "-n", seed.HERE/"storage-audit.sh"], check=True)
    factory = Path.home()/"rocknix-reference-result/storage.ext4"
    if factory.is_file() and seed.digest(factory) == "12affdad7bc2042cb590fea60fc015a7ee8d4374ebcc3b1c11098a64b9ffa3be":
        original, candidate = Path(d)/"offline", Path(d)/"candidate"
        shutil.copyfile(factory, original)
        name = "/.config/PortMaster/release/PortMaster.zip"
        debug(original, f"rm {name}\nwrite /dev/null {name}\n")
        before = seed.digest(original)
        assert storage_migrate.migrate(original, candidate) == 20
        assert seed.digest(original) == before
        assert "Type: regular" in storage_migrate.debug(candidate, "stat " + name)
        assert seed.usage(candidate)["bytes_used"] < 100 * seed.MIB
    else:
        print("skip - captured factory STORAGE unavailable for migration comparison")
    check_exhaustion(a, b)
