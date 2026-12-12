#!/usr/bin/env python3
"""Exercise the real ext4 allocator, including failed writes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage_seed as seed

if not seed.TREE.is_dir() or not all(shutil.which(tool, path=seed.ENV["PATH"])
                                     for tool in ("mke2fs", "debugfs", "e2fsck")):
    print("SKIP: pinned ROCKNIX defaults and e2fsprogs required")
    sys.exit(77)


def debug(image, commands):
    return subprocess.run(["debugfs", "-w", "-f", "-", str(image)], env=seed.ENV,
                          input=commands, capture_output=True, text=True, check=True)


with tempfile.TemporaryDirectory() as d:
    a, b = Path(d)/"blocks", Path(d)/"inodes"
    seed.build(a)
    seed.build(b)
    assert seed.digest(a) == seed.digest(b)
    assert "STORAGE_SHA=" + seed.digest(a) in (seed.HERE/"build-stock-root-compat.sh").read_text()
    assert a.stat().st_size == seed.SIZE
    assert seed.usage(a)["bytes_used"] < 24 * seed.MIB
    for name, data in seed.defaults(seed.TREE).items():
        assert subprocess.check_output(["debugfs", "-R", f'cat "/{name}"', a],
                                       env=seed.ENV, stderr=subprocess.DEVNULL) == data
    cfg = seed.defaults(seed.TREE)[".config/system/configs/system.cfg"]
    assert b"password" not in cfg and b"system.suspendmode=off\n" in cfg
    assert "Mode:  0000" in debug(a, "stat /.cache/shadow\n").stdout
    assert seed.defaults(seed.TREE)[".cache/shadow"] == b"root:*:1:0:99999:7:::\n"
    # Exercise the upstream merge with a dummy password and a service
    # account. Keep the fixture independent of any real account database.
    cache = Path(d)/"cache"
    dest = Path(d)/"state"
    cache.mkdir()
    dest.mkdir()
    (cache/"shadow").write_text("root:fixture:1:0:99999:7:::\nnobody:*:1:0:99999:7:::\n")
    (dest/"shadow").write_bytes(seed.defaults(seed.TREE)[".cache/shadow"])
    setup = (seed.TREE/"usr/bin/usercache-setup").read_text()
    setup = setup.replace("/usr/cache", "cache").replace("/storage/.cache", "state")
    subprocess.run(["bash", "-c", setup], cwd=d, check=True, capture_output=True)
    (dest/"shadow").chmod(0o600)
    assert (dest/"shadow").read_bytes() == b"root:*:1:0:99999:7:::\nnobody:*:1:0:99999:7:::\n"
    for name in (".cache/systemd-machine-id", ".config/syncthing",
                 ".config/PortMaster", ".config/ppsspp", ".config/drastic", ".ssh/authorized_keys"):
        assert "not found" in debug(a, f"stat /{name}\n").stderr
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
    debug(a, "write /dev/null /growth\nfallocate /growth 0 60100\n")
    assert seed.usage(a)["bytes_available"] < seed.MIB
    failed = debug(b, "".join(f"write /dev/null /file{i}\n" for i in range(16314)))
    assert "allocate inode" in failed.stderr and not seed.usage(b)["inodes_free"]
    for image, reason in ((a, "blocks"), (b, "inodes")):
        try:
            seed.check_budget(seed.usage(image))
        except ValueError as e:
            assert reason in str(e)
        else:
            raise AssertionError("accepted exhausted filesystem")
        assert debug(image, "cat /.bird-storage\n").stdout.endswith("bird-storage-v1\n")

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
