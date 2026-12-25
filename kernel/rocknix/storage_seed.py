#!/usr/bin/env python3
"""Build a fresh writable image without opening a previously booted card."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
WORK = HERE.parent / "work"
TREE = WORK / "rocknix-system-exact-20260701"
MIB = 1024**2
SIZE = 256 * MIB
EPOCH = "1782864000"
UUID = "20d09104-26dc-4088-9ec2-f82f8cddb401"
OVERLAYS = "assets cores database joypads overlays shaders".split()
# The installed filesystem is addressed by path, never by this template UUID.
ENV = dict(os.environ, LC_ALL="C", TZ="UTC", E2FSPROGS_FAKE_TIME=EPOCH,
           PATH="/opt/homebrew/opt/e2fsprogs/sbin:" + os.environ["PATH"])


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(MIB), b""):
            h.update(chunk)
        return h.hexdigest()


def defaults(tree):
    files = {}
    for row in (HERE / "storage-defaults.sha256").read_text().splitlines():
        expected, name = row.split("  ", 1)
        source = tree / "usr/config" / name
        if source.is_symlink() or digest(source) != expected:
            raise ValueError(f"unexpected ROCKNIX default {name}")
        files[".config/" + name] = source.read_bytes()
    cfg = ".config/system/configs/system.cfg"
    settings = {}
    for line in files[cfg].decode().splitlines():
        if line and line[0].islower() and "=" in line:
            key, value = line.split("=", 1)
            if "password" not in key and "username" not in key:
                settings[key] = value
    settings.update({"system.suspendmode": "off", "system.suspend.enable": "1",
                     "system.suspend.enable_timed_shutdown": "1",
                     "system.suspend.park_cores": "0", "system.timezone": "UTC",
                     "clouddrive.mounted": "0", "ssh.enabled": "0", "wifi.enabled": "0"})
    if not settings.get("system.hostname"):
        raise ValueError("missing hostname would trigger full stock recovery")
    files[cfg] = files[cfg + ".backup"] = "".join(
        sorted(f"{k}={v}\n" for k, v in settings.items())).encode()
    files[".config/sleep.conf.d/sleep.conf"] = (HERE / "stock-root/bird-sleep.conf").read_bytes()
    files[".configured"] = b""  # userconfig-setup would rsync every application.
    files[".bird-storage"] = b"bird-storage-v1\n"
    # usercache-setup imports the upstream password when this line is
    # missing, but preserves an existing root entry during the merge.
    # Generate a non-password marker. Never read the source shadow file.
    files[".cache/shadow"] = b"root:*:1:0:99999:7:::\n"
    return files


def usage(image):
    with image.open("rb") as f:
        f.seek(1024)
        sb = f.read(1024)
    if sb[56:58] != b"\x53\xef":
        raise ValueError("not ext4")
    nodes, blocks, reserved, free, unused, _, shift = struct.unpack_from("<7I", sb)
    size = 1024 << shift
    if blocks * size != image.stat().st_size or free > blocks or unused > nodes:
        raise ValueError("unexpected filesystem geometry")
    return dict(bytes_used=(blocks-free)*size, bytes_available=(free-reserved)*size,
                inodes_used=nodes-unused, inodes_free=unused)


def check_budget(stats):
    # Include both standalone emulators after first use, caches and profiles.
    if stats["bytes_available"] < SIZE // 2 + 80*MIB:
        raise ValueError("insufficient free blocks")
    if stats["inodes_free"] < 8192 + 2048:
        raise ValueError("insufficient free inodes")


def source_defaults(tree, files, links):
    # The stock installer and updates keep their own profiles. Only a new
    # independent image knows both the frontend and the fixed panel policy.
    # PID 1 sees a provisioned filesystem but generates and syncs its own
    # identity. Missing and "uninitialized" still trigger first-boot recovery.
    files[".cache/systemd-machine-id"] = b""
    cfg = ".config/retroarch/retroarch.cfg"
    for key, old, new in (("video_fullscreen_x", "640", "0"),
                          ("video_fullscreen_y", "480", "0"),
                          ("network_cmd_enable", "false", "true")):
        before = f'{key} = "{old}"\n'.encode()
        if files[cfg].count(before) != 1:
            raise ValueError(f"unexpected first-use setting {key}")
        files[cfg] = files[cfg].replace(before, f'{key} = "{new}"\n'.encode())
    opt = "retroarch/config/Gambatte/Gambatte.opt"
    path = tree / "usr/config" / opt
    option = None if path.is_symlink() else path.read_bytes()
    if option != b'gambatte_gbc_color_correction = "disabled"\n':
        raise ValueError("unexpected Gambatte default")
    files[".config/" + opt] = option
    files[".config/profile.d/080-dual_screen_mode"] = b"DEVICE_HAS_DUAL_SCREEN=false\n"
    files[".config/profile.d/095-sway"] = (
        b"WLR_DRM_DEVICES=/dev/dri/card1\nWLR_BACKENDS=drm,libinput\nWLR_CON=DSI-1\n")
    links[".config/profile.d/999-export"] = "/etc/profile.d/999-export"


def build(output, tree=TREE, *, source=False):
    files = defaults(tree)
    # A parent build epoch takes precedence over E2FSPROGS_FAKE_TIME.
    # Use explicit zero writes: host fallocate changes the superblocks'
    # lifetime write counters even when the filesystem contents match.
    env = dict(ENV, SOURCE_DATE_EPOCH=EPOCH, UNIX_IO_NOZEROOUT="1")
    stamp = "@" + EPOCH  # Bare digits can be parsed as a calendar date by debugfs.
    dirs = set(".cache .config/profile.d .config/modprobe.d .config/system.d .local "
               ".ssh .update backup bird-data games-external games-internal media "
               "playlists remappings roms".split())
    links = {".config/locale": "/usr/config/locale",
             ".config/SDL-GameControllerDB/gamecontrollerdb.txt":
             "/usr/config/SDL-GameControllerDB/gamecontrollerdb.txt"}
    if source:
        source_defaults(tree, files, links)
    for name in OVERLAYS:
        dirs.update((name, f".tmp/{name}-workdir"))
    for name in list(files) + list(links) + list(dirs):
        dirs.update(str(p) for p in Path(name).parents if str(p) != ".")
    with tempfile.TemporaryDirectory(dir=output.parent) as d:
        tmp = Path(d)
        image = tmp / "seed"
        # e2fsprogs' own defaults and Ubuntu Noble's differ, so name both. Linux
        # reads an orphan_file whole at every mount, 13 ms on A. Without one the
        # list of deleted but open files is in the superblock.
        subprocess.run(["mke2fs", "-q", "-t", "ext4", "-b", "4096", "-I", "256",
                        "-O", "metadata_csum_seed,^orphan_file",
                        "-N", "16384", "-m", "0", "-L", "STORAGE", "-U", UUID,
                        "-E", f"hash_seed={UUID},root_owner=0:0,lazy_itable_init=0,lazy_journal_init=0",
                        str(image), str(SIZE // 4096)], env=env, check=True)
        # mkfs inherits the host's char signedness. Pin signed directory
        # hashes on this new image before adding anything. Write the backup
        # at the same point as mkfs, then populate only the primary as usual.
        commands = ["set_super_value flags 1", "close -a", "open -w seed"]
        for name in sorted(dirs):
            commands.append(f"mkdir /{name}")
            if name in (".ssh", ".local", ".cache"):
                commands.append(f"set_inode_field /{name} mode 040700")
        for name, target in links.items():
            commands.append(f"symlink /{name} {target}")
        for i, (name, data) in enumerate(sorted(files.items())):
            (tmp / str(i)).write_bytes(data)
            commands.append(f'write {i} "/{name}"')
            mode = "0100000" if name == ".cache/shadow" else "0100644"
            if name == ".cache/systemd-machine-id":
                mode = "0100444"
            for field, value in (("uid", 0), ("gid", 0), ("mode", mode),
                                 ("atime", stamp), ("ctime", stamp), ("mtime", stamp)):
                commands.append(f'set_inode_field "/{name}" {field} {value}')
        # debugfs can return success after a failed individual command.
        result = subprocess.run(["debugfs", "-w", "-f", "-", "seed"], cwd=tmp,
                                env=env, check=True, input="\n".join(commands)+"\n",
                                capture_output=True, text=True)
        if result.stderr.splitlines()[1:]:
            raise ValueError(result.stderr)
        subprocess.run(["e2fsck", "-fn", str(image)], check=True, env=env,
                       stdout=subprocess.DEVNULL)
        check_budget(usage(image))
        image.chmod(0o644)
        os.link(image, output)  # Never replace an existing image.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--tree", type=Path, default=TREE)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--source", action="store_true", help="prepare a new independent system profile")
    args = parser.parse_args()
    if not args.inspect:
        build(args.image, args.tree, source=args.source)
    print(usage(args.image), digest(args.image))
