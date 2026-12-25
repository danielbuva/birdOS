#!/usr/bin/env python3
"""Put a build beside the installed one, to start it from memory, and take it off again.

  beside.py UNIT LAB check FILES OUT     look only: is this the unit, is there room, are the files whole
  beside.py UNIT LAB put FILES OUT       copy FILES/boot to BIRD and FILES/runtime/ROCKNIX-SYSTEM to the data partition
  beside.py UNIT LAB remove RELEASE OUT  erase what `put` copied, through offline.erase

UNIT is A, B or C. LAB is the private device lab folder with each unit's identity, as digests.
Nothing is written before the handheld at the end of the cable has shown that it is this unit
with its own card. The selector is never touched, so every restart leads to the installed build.
OUT keeps the saves' digests from before, and says what was put, which `remove` asks for.
Then: trial.py FILES/boot PAYLOAD OUT, with BIRD_USB_SLOT as for bird-usb.sh.
"""
import hashlib, io, json, os, re, subprocess, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
UNITS = {"A": (1, "muos.json"), "B": (2, "stock.json"), "C": (0, "bird.json")}    # cable slot, identity
BIRD, DATA = "/flash/bird-releases", "/storage/bird-data/Bird/runtime"
RELEASE = r"v[0-9][0-9A-Za-z.]*-[0-9A-Za-z.-]*"
SPARE = 32 << 20    # what has to stay free on each partition

WHO = r"""od -An -tx1 -N16 /sys/bus/nvmem/devices/*sid*/nvmem | tr -d ' \n'; echo
cat /sys/block/mmcblk0/device/cid
tr ' ' '\n' </proc/cmdline | sed -n 's/^bird_release=//p'
sed -n 's/.*bird_release=\([^ ]*\).*/\1/p' /flash/extlinux/extlinux.conf
cat /sys/class/power_supply/battery/capacity
df -Pk /flash /storage/bird-data | awk 'NR > 1 { print $4 }'"""
SAVES = "cd /storage/bird-data && if [ -d Saves ]; then find Saves -type f -exec sha256sum {} + | LC_ALL=C sort -k2; fi"
ERASE = r"""
import sys
from pathlib import Path
from offline import erase
for top in sys.argv[1:]:
    top = Path(top)
    if top.is_dir():
        under = sorted(top.rglob("*"), key=lambda p: len(p.parts), reverse=True)
        erase([p for p in under if not p.is_dir()] + [p for p in under if p.is_dir()] + [top])
"""


def stop(why):
    raise SystemExit("beside.py: " + why)


def ssh(command, data=None):
    env = dict(os.environ, BIRD_USB_SLOT=str(SLOT))
    done = subprocess.run([ROOT / "bird-usb.sh", "ssh", command], input=data, capture_output=True, env=env)
    if done.returncode:
        stop(f"on the unit: {command[:60]}: {done.stderr.decode(errors='replace').strip()[-400:]}")
    return done.stdout.decode(errors="replace").strip()


def digest(hexed, what):
    if not re.fullmatch("[0-9a-f]{32}", hexed) or len(set(hexed)) == 1:
        stop(f"the unit gives no {what}")
    return hashlib.sha256(bytes.fromhex(hexed)).hexdigest()


def unit(name, lab):
    """The running and the selected release and the free bytes, once the unit has shown who it is."""
    known = json.loads((lab / UNITS[name][1]).read_text())
    card = (lab / "B.cid.sha256").read_text().strip() if name == "B" else known["card"]
    lines = ssh(WHO).split("\n")
    if len(lines) != 7:
        stop(f"unexpected answer from the unit, {len(lines)} lines")
    sid, cid, running, selected, battery, *free = lines
    if digest(sid.lower(), "chip number") != known["sid"]:
        stop(f"this is not {name}")
    if digest(cid.lower(), "card number") != card:
        stop(f"{name} holds another card")
    if running != selected:
        stop(f"{running} runs, but the card selects {selected}: restart it first")
    if int(battery) < 30:
        stop(f"battery at {battery} %")
    return running, [int(k) * 1024 for k in free]


def whole(files):
    """The release in FILES, after comparing every file with its own list."""
    boot, system = files / "boot", files / "runtime/ROCKNIX-SYSTEM"
    rows = [line.split("\t") for line in (boot / "deploy-manifest.tsv").read_text().splitlines()]
    release, = [row[1] for row in rows if row[0] == "release"]
    if not re.fullmatch(RELEASE, release):
        stop("no release name")
    listed = {row[1]: row for row in rows if row[0] == "file"}
    listed["ROCKNIX-SYSTEM"], = [row for row in rows if row[:2] == ["input", "ROCKNIX-SYSTEM"]]
    for name, row in listed.items():
        path = system if name == "ROCKNIX-SYSTEM" else boot / name
        with path.open("rb") as f:
            if path.stat().st_size != int(row[3]) or hashlib.file_digest(f, "sha256").hexdigest() != row[4]:
                stop(f"{name} is not the one in the build's list")
    if f"bird_release={release} " not in (boot / "extlinux/extlinux.conf").read_text() + " ":
        stop("the selector names another release")
    if not (boot / ".complete").is_file():
        stop("the build is not finished")
    return release


def places(release):
    return f"{BIRD}/{release}", f"{DATA}/{release}"


def put(name, lab, files, out, really):
    release = whole(files)
    installed, free = unit(name, lab)
    bird, data = places(release)
    boot = sorted(p for p in (files / "boot").rglob("*") if p.is_file())
    system = files / "runtime/ROCKNIX-SYSTEM"
    need = sum(p.stat().st_size + 32768 for p in boot), system.stat().st_size
    for there, wants, what in zip(free, need, ("BIRD", "the data partition")):
        if there - wants < SPARE:
            stop(f"{what} has {there >> 20} MB free, {wants >> 20} are needed and {SPARE >> 20} have to stay")
    if ssh(f"ls -d {bird} {data} 2>/dev/null || :"):
        stop(f"{release} is on the card already")
    print(f"{name}: {installed} installed, {release} fits: {need[0] >> 20} and {need[1] >> 20} MB")
    if not really:
        return
    out.mkdir(parents=True)
    (out / "saves.txt").write_text(ssh(SAVES) + "\n")
    # Before the first byte, so that `remove` works after a copy that broke off.
    (out / "placed.json").write_text(json.dumps(dict(unit=name, release=release, installed=installed)) + "\n")
    with system.open("rb") as f:
        env = dict(os.environ, BIRD_USB_SLOT=str(SLOT))
        subprocess.run([ROOT / "bird-usb.sh", "ssh", f"mkdir -p {data} && cat >{data}/ROCKNIX-SYSTEM && sync"], stdin=f, env=env, check=True)
    pack = io.BytesIO()
    with tarfile.open(fileobj=pack, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path in boot:
            entry = tarfile.TarInfo(str(path.relative_to(files / "boot")))
            entry.size, entry.mode = path.stat().st_size, 0o755 if os.access(path, os.X_OK) else 0o644
            with path.open("rb") as f:
                tar.addfile(entry, f)
    ssh(f"mount -o remount,rw /flash && mkdir {bird} && tar -xf - -o -C {bird}; rc=$?; sync; mount -o remount,ro /flash; exit $rc", pack.getvalue())
    ssh("echo 3 >/proc/sys/vm/drop_caches")    # what is compared comes from the card
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(files / 'boot')}\n" for p in boot)
    ssh(f"cd {bird} && sha256sum -c - >/dev/null", sums.encode())
    with system.open("rb") as f:
        ours = hashlib.file_digest(f, "sha256").hexdigest()
    if ssh(f"sha256sum {data}/ROCKNIX-SYSTEM").split()[0] != ours:
        stop("the card holds another ROCKNIX-SYSTEM than was sent")
    print(f"{release} lies beside {installed} on {name}, read back from the card")


def remove(name, lab, release, out):
    if not re.fullmatch(RELEASE, release):
        stop("no release name")
    placed = json.loads((out / "placed.json").read_text())
    if (placed["unit"], placed["release"]) != (name, release):
        stop(f"this folder says that {placed['release']} was put on {placed['unit']}")
    installed, _ = unit(name, lab)
    if release == installed:
        stop("that is the installed build")
    bird, data = places(release)
    # This checkout's eraser: names leave the card before their blocks are free. Builds before 18 have none.
    pack = io.BytesIO()
    with tarfile.open(fileobj=pack, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path in sorted((ROOT / "kernel/rocknix/provision").glob("*.py")):
            tar.add(path, path.name)
    ssh("rm -rf /run/trial-update; mkdir /run/trial-update && tar -xf - -o -C /run/trial-update", pack.getvalue())
    python = "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/run/trial-update python3"
    ssh(f"{python} -c 'from offline import erase'")
    ssh(f"mount -o remount,rw /flash && {python} - {bird} {data}; rc=$?; sync; mount -o remount,ro /flash; "
        "rm -rf /run/trial-update; exit $rc", ERASE.encode())
    if ssh(f"ls -d {bird} {data} 2>/dev/null || :"):
        stop(f"{release} is still there")
    (out / "saves-after.txt").write_text(ssh(SAVES) + "\n")
    same = (out / "saves-after.txt").read_bytes() == (out / "saves.txt").read_bytes()
    print(f"{release} is off {name}, {installed} stays. Saves {'as before' if same else 'CHANGED, compare saves.txt with saves-after.txt'}")


def main(argv):
    global SLOT
    if len(argv) != 5 or argv[0] not in UNITS or argv[2] not in ("check", "put", "remove"):
        stop(__doc__)
    name, lab, what, thing, out = argv[0], Path(argv[1]), argv[2], argv[3], Path(argv[4])
    SLOT = UNITS[name][0]
    if what == "remove":
        remove(name, lab, thing, out)
    else:
        put(name, lab, Path(thing), out, what == "put")


if __name__ == "__main__":
    main(sys.argv[1:])
