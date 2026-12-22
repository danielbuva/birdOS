#!/usr/bin/env python3
"""Run the birdOS audio session in an AArch64 guest, without root or Docker.

  audio_guest.py check               exercise bird-audio (tools/system/check-audio.sh)
  audio_guest.py check wireplumber   the same checks on WirePlumber, for reference
  audio_guest.py time [N]            alternate both, N boots each (default 3)
  audio_guest.py compare OLD NEW [N] the birdOS session on two PipeWire builds
                                     from pipewire_build.sh, N boots each

BIRD_PIPEWIRE=TREE runs "check" on such a build instead of Ubuntu's.
"compare" counts instructions instead of host time: every emulated
instruction advances the guest's clock by 2 ns, so a busy host changes
nothing and repeated boots differ little.

The guest is Ubuntu 25.04's kernel, PipeWire 1.2.7 and WirePlumber 0.5.8 with
birdOS's codec profile and WirePlumber settings; SYSTEM has 1.2.8
and 0.5.5. pipewire_build.sh builds those and the waiting 1.6.12.
snd-dummy stands in for the codec. Emulated times compare the two arms with
each other and nothing else.

Needs: apt-get and dpkg-deb, aarch64-linux-gnu-gcc, qemu-system-aarch64,
mke2fs, zstd. Everything goes to kernel/work/audio-guest (about 1.5 GB);
delete it when done.
"""
from pathlib import Path
import gzip
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
SYSTEM = REPO / "tools/system"
WORK = Path(os.environ.get("BIRD_AUDIO_GUEST", REPO / "kernel/work/audio-guest"))
KERNEL = "6.14.0-15-generic"
LIB = "usr/lib/aarch64-linux-gnu"
PACKAGES = """bash coreutils grep mawk busybox-static udev pipewire pipewire-bin pipewire-pulse
    pipewire-alsa wireplumber pulseaudio-utils alsa-utils alsa-ucm-conf libpipewire-0.3-dev
    libspa-0.2-dev libpulse-dev""".split()
MODULES = "soundcore snd snd-timer snd-pcm snd-hrtimer snd-dummy snd-aloop".split()
INIT = """#!/usr/bin/busybox sh
export PATH=/usr/local/bin:/usr/bin:/usr/sbin HOME=/storage LANG=C.UTF-8
/usr/bin/busybox mount -t proc proc /proc
/usr/bin/busybox mount -t sysfs sysfs /sys
/usr/bin/busybox mount -t tmpfs run /run
/usr/bin/busybox mount -t tmpfs tmp /tmp
/usr/bin/busybox mkdir -p /dev/shm /tmp/check
/usr/bin/busybox mount -t tmpfs shm /dev/shm
/usr/bin/busybox ln -sfn /proc/self/fd /dev/fd
/usr/bin/busybox tar xf /dev/vda -C /tmp/check
# A hung check still ends, with its log.
( sleep 170; echo TIMEOUT; tail -30 /run/audio.log; echo o >/proc/sysrq-trigger ) &
bash /tmp/check/check-audio.sh $(cat /tmp/check/arguments) 2>&1
echo o >/proc/sysrq-trigger
sleep 9
"""


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)


def cc(*args):
    run("aarch64-linux-gnu-gcc", "-mcpu=cortex-a53", "-Os", "-std=gnu11", "-Wall", "-Wextra",
        "-Werror", "-Wno-missing-field-initializers", "-Wno-unused-parameter", *args)


def fetch():
    """Unpack the pinned release's packages. Nothing is configured or run."""
    root = WORK / "root"
    if (WORK / "ready").exists():
        return root
    shutil.rmtree(WORK, ignore_errors=True)
    apt = WORK / "apt"
    for d in ("state/lists/partial", "cache/archives/partial", "etc/apt.conf.d", "etc/preferences.d"):
        (apt / d).mkdir(parents=True)
    (apt / "status").touch()
    keyring = Path(os.environ.get("BIRD_GUEST_UBUNTU_KEYRING",
                                  "/usr/share/keyrings/ubuntu-archive-keyring.gpg")).resolve()
    if not keyring.is_file():
        raise SystemExit("Ubuntu archive keyring missing; set BIRD_GUEST_UBUNTU_KEYRING "
                         "to a trusted local keyring (see tools/cloud/README.md)")
    if any(c.isspace() or c in "[]#" for c in str(keyring)):
        raise SystemExit("Ubuntu archive keyring path cannot contain whitespace, [, ], or #")
    (apt / "etc/sources.list").write_text(
        f"deb [signed-by={keyring}] https://ports.ubuntu.com/ubuntu-ports plucky main universe\n")
    (apt / "apt.conf").write_text(
        f'APT::Architecture "arm64"; APT::Architectures {{ "arm64"; }};\n'
        f'Dir::State "{apt}/state"; Dir::State::status "{apt}/status"; Dir::Cache "{apt}/cache";\n'
        f'Dir::Etc "{apt}/etc"; APT::Install-Recommends "false"; Debug::NoLocking "true";\n')
    env = dict(os.environ, APT_CONFIG=str(apt / "apt.conf"))
    run("apt-get", "update", "-qq", env=env)
    run("apt-get", "install", "-y", "-d", "-qq", *PACKAGES, env=env, stdout=subprocess.DEVNULL)
    run("apt-get", "download", "-qq", *(f"linux-{p}-{KERNEL}" for p in ("image", "modules", "modules-extra")),
        env=env, cwd=apt)
    root.mkdir()
    # Merged /usr first, or packages would create real /bin and /lib.
    for d in ("bin", "sbin", "lib"):
        (root / "usr" / d).mkdir(parents=True)
        (root / d).symlink_to("usr/" + d)
    for deb in sorted((apt / "cache/archives").glob("*.deb")):
        run("dpkg-deb", "-x", deb, root, stderr=subprocess.DEVNULL)
    kernel = WORK / "kernel"
    for deb in apt.glob("linux-*.deb"):
        run("dpkg-deb", "-x", deb, kernel, stderr=subprocess.DEVNULL)
    (WORK / "Image").write_bytes(gzip.decompress((kernel / f"boot/vmlinuz-{KERNEL}").read_bytes()))
    shutil.rmtree(root / "usr/lib/modules", ignore_errors=True)
    (root / "usr/lib/modules").mkdir()
    for name in MODULES:
        source = next(kernel.rglob(name + ".ko.zst"), None)
        if source:    # else it is built in
            run("zstd", "-dqf", source, "-o", root / f"usr/lib/modules/{name}.ko")
    for d in ("doc", "man", "locale"):
        shutil.rmtree(root / "usr/share" / d, ignore_errors=True)
    (root / "usr/bin/sh").unlink(missing_ok=True)
    (root / "usr/bin/sh").symlink_to("bash")
    (root / "usr/local/bin").mkdir(parents=True, exist_ok=True)
    for name in ("mount", "insmod", "tar", "cut", "sleep", "awk", "ps"):
        if not any((root / d / name).exists() for d in ("usr/bin", "usr/sbin")):
            (root / "usr/local/bin" / name).symlink_to("/usr/bin/busybox")
    shutil.rmtree(apt)
    shutil.rmtree(kernel)
    (WORK / "ready").touch()
    return root


def replace_pipewire(tree, build):
    """Put a source-built PipeWire (and WirePlumber) in place of Ubuntu's."""
    build = Path(build).resolve(strict=True)
    parts = [f"{LIB}/pipewire-0.3", f"{LIB}/spa-0.2", "usr/share/pipewire", "usr/include/pipewire-0.3",
             "usr/include/spa-0.2", "usr/share/alsa-card-profile"]
    if any((build / LIB).glob("libwireplumber-*")):
        parts += [f"{LIB}/wireplumber-0.5", "usr/share/wireplumber"]
        for old in (tree / LIB).glob("libwireplumber-*"):
            old.unlink()
    for part in parts:
        shutil.rmtree(tree / part, ignore_errors=True)
    for old in [*(tree / LIB).glob("libpipewire-0.3.so*"), *(tree / LIB).glob("alsa-lib/libasound_module_*_pipewire.so")]:
        old.unlink()
    run("cp", "-a", "--remove-destination", f"{build}/usr", f"{tree}/")
    # Stripped, as SYSTEM ships it. Page cache and PSS depend on it.
    for path in [*(tree / LIB).glob("libpipewire-0.3.so.0.*"), *(tree / LIB).glob("libwireplumber-0.5.so.0.*"),
                 *(tree / LIB / "pipewire-0.3").glob("*.so"), *(tree / LIB / "spa-0.2").rglob("*.so")]:
        run("aarch64-linux-gnu-strip", "--strip-unneeded", path)


def compose(root, build=None, name="root"):
    """Add birdOS's own files and make the image."""
    image, tree = WORK / f"{name}.img", WORK / "tree"
    shutil.rmtree(tree, ignore_errors=True)
    run("cp", "-a", root, tree)
    if build:
        replace_pipewire(tree, build)
    for d in ("dev", "proc", "sys", "run", "tmp", "storage"):
        (tree / d).mkdir(exist_ok=True)
    # Unpacking may refuse absolute links. These two carry the ALSA plugin.
    for name in ("50-pipewire.conf", "99-pipewire-default.conf"):
        (tree / "etc/alsa/conf.d" / name).unlink(missing_ok=True)
        shutil.copy(tree / "usr/share/alsa/alsa.conf.d" / name, tree / "etc/alsa/conf.d" / name)
    wp = tree / "usr/share/wireplumber"
    with tempfile.TemporaryDirectory() as units:
        run("sh", SYSTEM / "audio.sh", units, wp / "wireplumber.conf.d",
            tree / "usr/share/alsa-card-profile/mixer/profile-sets", wp / "scripts/device/state-routes.lua",
            tree / "usr/share/pipewire")
    # ROCKNIX's 89-*.conf files do this for SYSTEM.
    (wp / "wireplumber.conf.d/89-no-bus.conf").write_text("wireplumber.profiles = { main = {\n" + "".join(
        f"  {name} = disabled\n" for name in (
            "support.reserve-device", "monitor.alsa.reserve-device", "support.portal-permissionstore",
            "support.logind", "monitor.bluez.seat-monitoring")) + "} }\n")
    libs = WORK / "libs"
    shutil.rmtree(libs, ignore_errors=True)
    libs.mkdir()
    for name in ("pipewire-0.3", "pulse"):
        shutil.copy((tree / LIB / f"lib{name}.so.0").resolve(), libs / f"lib{name}.so")
    link = ("-L", libs, "-Wl,-z,relro,-z,now,--allow-shlib-undefined")
    cc("-fPIC", "-shared", "-fvisibility=hidden", "-s", "-D_REENTRANT",
       "-isystem", tree / "usr/include/spa-0.2", "-isystem", tree / "usr/include/pipewire-0.3",
       "-o", tree / LIB / "pipewire-0.3/libpipewire-module-bird-audio.so", SYSTEM / "bird-audio.c",
       *link, "-lpipewire-0.3")
    init = tree / "init"
    init.write_text(INIT)
    init.chmod(0o755)
    check = WORK / "check"
    shutil.rmtree(check, ignore_errors=True)
    check.mkdir()
    cc("-static", "-o", check / "check-controls", SYSTEM / "check-controls.c")
    cc("-static", "-o", check / "check-uevent", SYSTEM / "check-uevent.c")
    # Only Pulse's own headers: the C library's belong to the compiler.
    shutil.copytree(tree / "usr/include/pulse", libs / "pulse")
    cc("-isystem", libs, "-o", check / "bird-gain", SYSTEM / "bird-gain.c", *link, "-lpulse")
    shutil.copy(SYSTEM / "check-audio.sh", check)
    # The guest has no HDMI connector: the session reads a file the check writes.
    module = "{ name = libpipewire-module-bird-audio }"
    conf = (SYSTEM / "bird-pipewire.conf").read_text()
    assert conf.count(module) == 1
    (check / "pipewire.conf").write_text(conf.replace(module, module[:-1] +
        "args = { bird.hdmi-status = /run/hdmi-status } }"))
    image.unlink(missing_ok=True)
    run("mke2fs", "-q", "-t", "ext4", "-d", tree, "-E", "root_owner=0:0", image, "700M",
        stdout=subprocess.DEVNULL)
    shutil.rmtree(tree)
    return image, check


def boot(image, check, *arguments, counted=False):
    (check / "arguments").write_text(" ".join(arguments))
    with tempfile.NamedTemporaryFile(dir=WORK, suffix=".tar") as disk:
        run("tar", "cf", disk.name, "--owner=0", "--group=0", "--mtime=@0", "-C", check, ".")
        os.truncate(disk.name, (os.path.getsize(disk.name) + 511) // 512 * 512)
        # virtio-mmio numbers its disks backwards: the check is vda.
        result = subprocess.run(
            ["qemu-system-aarch64", "-M", "virt", "-cpu", "cortex-a53", "-smp", "4", "-m", "1024",
             "-nographic", "-no-reboot", "-nic", "none", "-kernel", str(WORK / "Image"),
             *(("-icount", "shift=1,sleep=off") if counted else ()),
             "-append", "console=ttyAMA0 quiet loglevel=3 panic=-1 root=/dev/vdb rw init=/init",
             "-drive", f"file={image},if=none,id=a,format=raw,snapshot=on",
             "-device", "virtio-blk-device,drive=a",
             "-drive", f"file={disk.name},if=none,id=b,format=raw,readonly=on",
             "-device", "virtio-blk-device,drive=b"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240)
    return result.stdout.decode(errors="replace").replace("\r", "")


def collect(row, out, arm):
    result = re.search(r"^RESULT \w+ (.*)$", out, re.M)
    if not result:
        raise SystemExit(out)
    for key, value in re.findall(r"(\w+)=(\d+)", result[1]):
        row.setdefault(key, []).append(int(value))
    for client, value in re.findall(r"^start (\w+) (\d+)$", out, re.M):
        row.setdefault("first sound, " + client, []).append(int(value))


def report(rows):
    arms = list(rows)
    print(f"{'':24}" + "".join(f"{a:>28}" for a in arms))
    for key in rows[arms[-1]]:
        cells = (f"{statistics.median(v):g} [{min(v)}-{max(v)}]" for v in (rows[a][key] for a in arms))
        print(f"{key:24}" + "".join(f"{c:>28}" for c in cells))


def compare(old, new, count):
    root, rows = fetch(), {}
    builds = {name: compose(root, tree, name) for name, tree in (("old", old), ("new", new))}
    # Both arms share the check directory's name, not its bird-audio build:
    # that module is inside each image.
    for _ in range(count):
        for name, (image, check) in builds.items():
            collect(rows.setdefault(name, {}), boot(image, check, "time", "bird", counted=True), name)
    report(rows)


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] not in ("check", "time", "compare"):
        raise SystemExit(__doc__)
    if argv[0] == "compare":
        if len(argv) not in (3, 4):
            raise SystemExit(__doc__)
        return compare(argv[1], argv[2], int(argv[3]) if len(argv) > 3 else 3)
    image, check = compose(fetch(), os.environ.get("BIRD_PIPEWIRE"))
    if argv[0] == "check":
        arm = argv[1] if len(argv) > 1 else "bird"
        out = boot(image, check, "check", arm)
        print(out)
        raise SystemExit(0 if f"PASS audio session ({arm})" in out else 1)
    rows = {}
    for _ in range(int(argv[1]) if len(argv) > 1 else 3):
        for arm in ("wireplumber", "bird"):
            collect(rows.setdefault(arm, {}), boot(image, check, "time", arm), arm)
    report(rows)


if __name__ == "__main__":
    main()
