#!/usr/bin/env python3
"""Update a running handheld over the developer link with a signed one-build bundle.

bird-update.py install BUNDLE PUBLIC_KEY   send, verify and select a build
bird-update.py install-skipping BUNDLE PUBLIC_KEY   the same from a build older than it follows
bird-update.py revert PUBLIC_KEY           before accept: select the old build
bird-update.py accept PUBLIC_KEY           running the new build: delete the old
bird-update.py card-fast PUBLIC_KEY        the memory card at 1.8 V from the next start on (docs/CARD_1V8.md)
bird-update.py card-usual PUBLIC_KEY       and at 3.3 V again. Restart after either

Set BIRD_USB_SLOT for the unit. Restart after install or revert. All decisions
and writes are offline.py's (docs/ONE_BUILD_UPDATE.md). This adds only the
transport and a short writable window on BIRD, which is read-only while birdOS
runs. PUBLIC_KEY may hold the keys of both builds, if they differ. On a loader
that can, the new build gets one try (docs/LOADER_SAFETY.md): if it doesn't come
to its menu, the build before starts again.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PARTS = ("offline.py", "board_tree.py", "components.py", "layout.py", "handheld.py", "pack-mount.sh", "card_map.py",
         "themes.py", "wireless.py", "unlock.py")
sys.path.append(str(ROOT/"kernel/rocknix/provision"))  # On the device they sit beside this file.


def extents(path):
    """FAT runs of a file. The loader reads one run fastest."""
    import array
    import fcntl
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        word = array.array("i", [0])
        fcntl.ioctl(f, 2, word)  # FIGETBSZ
        block, last, runs = word[0], None, 0
        for i in range((size + block - 1)//block):
            word[0] = i
            fcntl.ioctl(f, 1, word)  # FIBMAP
            runs += last is None or word[0] != last + 1
            last = word[0]
    return runs


def receive(stream, into):
    """Unpack the build. tar would leave its blocks marked free on the card until
    long after: here each file's are marked before anything fills them."""
    import tarfile
    import offline as u
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for member in archive:
            path = into/member.name
            u.require((member.isdir() or member.isfile()) and ".." not in Path(member.name).parts
                      and into in path.parents, "unsafe name in the build")
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, path.open("xb") as out:
                out.truncate(member.size)
                u.sync_volume(path.parent)
                shutil.copyfileobj(source, out, 1 << 20)


def device(action, public, incoming, flash=Path("/flash"), data=Path("/storage/bird-data"),
           disk="/dev/mmcblk0", volume="/dev/mmcblk0p2", cmdline=Path("/proc/cmdline"), power=Path("/sys/class/power_supply/battery"),
           home=Path("/run/bird-home")):
    import offline as u
    import themes
    from handheld import Writable, check_files, check_loader
    # The handheld is writing its start beside the menu (themes.py home).
    u.require(not home.exists(), "the handheld is writing its start: try again, or restart it first")
    loader = check_loader(disk)
    check_files(volume, data)
    if action == "receive":
        u.clear(incoming)  # Left by a power cut.
        return receive(sys.stdin.buffer, incoming)
    u.require(int((power/"capacity").read_text()) >= 20, "battery below 20%")
    running, = [w.split("=", 1)[1] for w in cmdline.read_text().split() if w.startswith("bird_release=")]
    if action == "accept":
        # The selector, or the second one, may already name a build that never ran.
        u.require(u.selected(flash/u.SELECTOR) == running and not u.pending(flash), "restart into the new build before accepting it")
    installs = action in ("install", "install-skipping")
    with Writable(flash, Path("/run/bird-update/flash")) as bird:
        if installs:
            theme = themes.to_renew(bird, data)
            arm = (lambda: u.Word().set(u.TRIAL_ARMED)) if loader in u.FALLBACK_LOADERS else None
            result = u.install_build(bird, data, incoming, public, loader=loader, arm=arm, skip=action != "install")
            if theme and not arm:  # Or the new build starts with its own menu. After a try it does this itself.
                try:
                    why = themes.renew(bird, data, result["release"], Path("/run/bird-update"), theme[0])
                except (OSError, ValueError) as error:  # The update itself is done.
                    why = str(error)
                result["theme"] = why or "kept"
        else:
            result = (u.accept_build(bird, data, public) if action == "accept" else
                      u.card_speed(bird, data, public, action == "card-fast") if action in ("card-fast", "card-usual") else
                      u.revert_build(bird, data, public, running=running))
        kernel = u.paths(bird, data, result["release"])[0]/"KERNEL"
        result["kernel_extents"] = extents(kernel)
    result["running"] = running
    if installs:
        u.clear(incoming)
    print(u.encode(result).decode())


def host(action, *args):
    usb = str(ROOT/"bird-usb.sh")
    public = Path(args[-1])
    work, incoming = "/run/bird-update", "/storage/bird-data/Bird/incoming/update"

    def ssh(command, **kwargs):
        subprocess.run([usb, "ssh", command], check=True, **kwargs)

    def send(folder, names, command):
        tar = subprocess.Popen(["tar", "--format", "ustar", "-cf", "-", "-C", folder, *names], stdout=subprocess.PIPE,
                               env=dict(os.environ, COPYFILE_DISABLE="1"))
        ssh(command, stdin=tar.stdout)
        if tar.wait():
            raise SystemExit("could not read the files to send")

    def tool(action):
        return f"python3 -B {work}/tool/bird-update.py --device {action} {work}/tool/key.pub {incoming}"

    ssh(f"rm -rf {work}/tool", stdin=subprocess.DEVNULL)
    send(ROOT/"kernel/rocknix/provision", PARTS, f"mkdir -p {work}/tool && tar -xf - -C {work}/tool")
    other = os.environ.get("BIRD_DEVICE")
    if other:  # Another handheld's updater names its own model (provision/device_model.py).
        import device_model
        sent = device_model.updater((ROOT/"kernel/rocknix/provision/offline.py").read_text(), other)
        ssh(f"cat >{work}/tool/offline.py", input=sent.encode())
        for name, text in device_model.display_tools(other).items():
            ssh(f"cat >{work}/tool/{name}", input=text.encode())
    ssh(f"cat >{work}/tool/bird-update.py", stdin=Path(__file__).open("rb"))
    ssh(f"cat >{work}/tool/catalog.json", stdin=(ROOT/"site/catalog.json").open("rb"))
    ssh(f"cat >{work}/tool/key.pub", stdin=public.open("rb"))
    if action.startswith("install"):
        # Never rm: after a power cut a save may have its blocks by now.
        send(args[0], sorted(p.name for p in Path(args[0]).iterdir()), tool("receive"))
    try:
        ssh(tool(action), stdin=subprocess.DEVNULL)
    finally:
        subprocess.run([usb, "ssh", f"rm -rf {work}/tool"], stdin=subprocess.DEVNULL)


def main(argv):
    if argv[:1] == ["--device"] and len(argv) == 4:
        try:
            device(argv[1], Path(argv[2]), Path(argv[3]))
        except (OSError, ValueError, KeyError, EOFError) as error:
            sys.exit(f"bird-update: {argv[1]} stopped: {error}")
    elif len(argv) == {"install": 3, "install-skipping": 3, "revert": 2, "accept": 2,
                       "card-fast": 2, "card-usual": 2}.get(argv[0] if argv else ""):
        try:
            host(*argv)
        except subprocess.CalledProcessError as error:
            sys.exit(error.returncode)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
