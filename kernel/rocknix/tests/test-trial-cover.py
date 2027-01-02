#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The common start of every trial on a handheld (tools/a53/gaming-trial/shadow.sh): what a game or a person writes while the covers are on stays off
the card, by each of the paths that lead there, and what gets through is named. In a mount namespace of its own, with the folders of a real card."""
import os
import shutil
import subprocess as sp
import sys
from pathlib import Path

if os.environ.get("COVER_TEST") != "inside":
    if not shutil.which("unshare"):
        print("SKIP: unshare is needed for a private mount namespace")
        sys.exit(77)
    run = sp.run(["unshare", "-m" if os.geteuid() == 0 else "-rm", "--propagation", "private", sys.executable, "-B", __file__],
                 env=dict(os.environ, COVER_TEST="inside"))
    if run.returncode == 1 and sp.run(["unshare", "-m" if os.geteuid() == 0 else "-rm", "true"], capture_output=True).returncode:
        print("SKIP: no mount namespace here")
        sys.exit(77)
    sys.exit(run.returncode)

COVER = str(Path(__file__).resolve().parents[3] / "tools/a53/gaming-trial/shadow.sh")
RUN, D, R = Path("/run/bird-data"), Path("/storage/bird-data"), Path("/storage/roms")


def sh(*a):
    sp.run(a, check=True)


def cover(*a, code=0):
    p = sp.run(["bash", COVER, *a], capture_output=True, text=True)
    assert p.returncode == code, (a, p.returncode, p.stdout, p.stderr)
    return p.stdout


def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def card():
    return {str(p.relative_to(RUN)): p.read_bytes() if p.stat().st_size < 1 << 20 else p.stat().st_size
            for p in sorted(RUN.rglob("*")) if p.is_file()}


for d in ("/run", "/storage"):
    os.makedirs(d, exist_ok=True)
    sh("mount", "-t", "tmpfs", "tmpfs", d)
# Keep the script in reach even when the checkout itself lives in /tmp.
shutil.copyfile(COVER, "/run/cover.sh")
COVER = "/run/cover.sh"
sh("mount", "-t", "tmpfs", "tmpfs", "/tmp")
database = Path("/tmp/database")
database.mkdir()
upper = Path("/storage/database")
upper.mkdir()
Path("/tmp/defaults").mkdir()
Path("/storage/db-work").mkdir()
# Overlay filesystems are not available in every user namespace.
overlay = sp.run(["mount", "-t", "overlay", "-o", "lowerdir=/tmp/defaults,upperdir=/storage/database,workdir=/storage/db-work",
                  "none", str(database)], capture_output=True)
if overlay.returncode:
    print("skip - no overlay support, checking the database bind mount")
    sh("mount", "--bind", str(upper), str(database))
for d in (RUN, D, R, Path("/storage/media")):
    d.mkdir()
sh("mount", "-t", "tmpfs", "tmpfs", str(RUN))
for d in ("ROMS/NDS", "ROMS/PSP/PSP/SAVEDATA/A", "ROMS/bios/dc", "ROMS/ports/a port", "MEDIA", "Bird/log", "Bird/dev", "Bird/runtime"):
    (RUN / d).mkdir(parents=True)
sh("mount", "--bind", str(RUN), str(D))
sh("mount", "--bind", str(D / "ROMS"), str(R))
sh("mount", "--bind", str(D / "MEDIA"), "/storage/media")
put(D / "Saves/gb/a.gb/a.srm", "a person's save")
put(D / "States/x/b.zip/b.state.auto", "a person's place")
put(D / "Bird/state/recent.txt", "list\n")
put(D / "Bird/runtime/build", "as it is")
put(R / "NDS/a game.dsv", "ds save")
with open(R / "NDS/a game.nds", "wb") as f:
    f.truncate(32 << 20)
put(R / "PSP/PSP/SAVEDATA/A/DATA.BIN", "psp save")
put(R / "bios/dc/vmu_save_A1.bin", "memory card")
put(R / "ports/a port/save.dat", "port save")
put(Path("/storage/.config/retroarch/retroarch.cfg"), "settings")
lang = Path("/storage/.config/ppsspp/assets/lang")
lang.parent.mkdir(parents=True)
lang.symlink_to("/run/pack/lang")
put(Path("/storage/.cache/iwd/net"), "wifi")
os.symlink("retroarch.cfg", "/storage/.config/retroarch/link")
put(Path("/storage/.config/system/configs/system.cfg"), "audio.volume=0")
put(D / "Bird/runtime/storage.ext4", "holds /storage")
put(D / "Bird/log/init.txt", "a\n")
before = card()
# A service with mounts of its own, as the volume buttons' program: covers laid here later don't reach it by themselves.
service = sp.Popen(["unshare", "-m", "--propagation", "private", "sh", "-c", "echo; while read -r line; do eval \"$line\"; echo; done"],
                   stdin=sp.PIPE, stdout=sp.PIPE, text=True)
service.stdout.readline()
log = open(D / "Bird/log/init.txt", "a")


def there(line):
    service.stdin.write(line + "\n")
    service.stdin.flush()
    return service.stdout.readline()


print(cover("on", "ports/a port"), end="")
# The first launch mounts the pack after the folder has been copied.
Path("/run/pack/lang").mkdir(parents=True)
assert lang.is_dir()
(database / "cht/Test Core").mkdir(parents=True)
if not overlay.returncode:
    assert not (upper / "cht").exists()
there("echo audio.volume=5 >/storage/.config/system/configs/system.cfg")
there("echo there >>/storage/bird-data/Saves/gb/a.gb/there; echo there >/run/bird-data/ROMS/NDS/there.dsv")
assert there("wc -c <'/storage/roms/NDS/a game.nds'").strip() == str(32 << 20)   # shows through there too
service.stdout.readline()
assert "STOP" in cover("on", code=1)
# Every way in, and every way of writing.
put(RUN / "Saves/gb/a.gb/a.srm", "run")
assert (D / "Saves/gb/a.gb/a.srm").read_text() == "run"
put(D / "States/x/b.zip/new", "beside")
os.replace(D / "States/x/b.zip/new", D / "States/x/b.zip/b.state.auto")
put(R / "NDS/a game.dsv", "changed")
put(R / "NDS/ZZTEST.dsv", "ours")
(RUN / "ROMS/PSP/PSP/SAVEDATA/A/DATA.BIN").unlink()
put(D / "ROMS/bios/dc/vmu_save_A1.bin", "changed")
put(R / "ports/a port/save.dat", "changed")
put(Path("/storage/.config/dsperate/new.ini"), "a folder that was not there")
put(Path("/storage/.cache/iwd/net"), "the radio's own")
with open(D / "Bird/state/recent.txt", "a") as f:
    f.write("game\n")
assert (R / "NDS/a game.nds").stat().st_size == 32 << 20
try:
    open(R / "NDS/a game.nds", "r+b").close()
    raise AssertionError("a game could be written")
except OSError:
    pass
assert any(" /storage/roms/PSP/PSP " in l and "bird-shadow" in l for l in open("/proc/self/mountinfo"))
assert "STOP" in cover("drop", code=1)
os.mkdir("/run/bird")
os.mkdir("/run/bird/unsaved-1")
assert "a save is on its way" in cover("off", code=1)
os.rmdir("/run/bird/unsaved-1")
print("held open", file=log, flush=True)
put(D / "Bird/runtime/storage.ext4", "holds more of /storage")
put(Path("/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini"), "settings")
said = cover("off")   # what always changes is no fault, and names nothing
assert str(lang) not in said, said
assert not (database / "cht").exists() and not (upper / "cht").exists()
assert "1 files of the radios" in said and "1 files of the logs" in said and "iwd" not in said and "THE CARD CHANGED" not in said, said
for line in ("changed: /storage/bird-data/Saves/gb/a.gb/a.srm", "gone: /storage/roms/PSP/PSP/SAVEDATA/A/DATA.BIN",
             "new: /storage/roms/NDS/ZZTEST.dsv", "new: /storage/.config/dsperate/new.ini"):
    assert "in memory only, " + line in said, (line, said)
assert {k: v for k, v in card().items() if k not in ("Bird/log/init.txt", "Bird/runtime/storage.ext4")} == \
    {k: v for k, v in before.items() if k not in ("Bird/log/init.txt", "Bird/runtime/storage.ext4")}
assert Path("/storage/.config/system/configs/system.cfg").read_text() == "audio.volume=0"
assert "bird-shadow" not in there("grep -o bird-shadow /proc/self/mountinfo | sort -u | tr -d '\\n'")
assert not Path("/storage/.config/dsperate").exists()
assert "bird-shadow" not in Path("/proc/self/mountinfo").read_text()

# What a person may have played isn't thrown away.
assert "a.srm" in cover("drop", "ZZTEST", code=1)
assert Path("/run/bird-shadow").exists()
assert "ppsspp.ini" not in cover("drop", "ZZTEST", code=1)
cover("drop", "ZZTEST", "there.dsv", "a.gb", "b.zip", "a game", "SAVEDATA/A", "vmu_save", "a port")
assert not Path("/run/bird-shadow").exists()

# An actual edit in the database stays in the copies until it has been checked.
cover("on")
there("mkdir -p '/tmp/database/cht/Test Core' && printf changed >'/tmp/database/cht/Test Core/play.cht'")
assert (database / "cht/Test Core/play.cht").read_text() == "changed"
assert "in memory only, new: /tmp/database/cht/Test Core/play.cht" in cover("off")
assert "play.cht" in cover("drop", code=1)
cover("drop", "play.cht")
assert not (database / "cht").exists() and not (upper / "cht").exists()

# The pack can also disappear, and a real change to the link must still be reported.
cover("on")
Path("/run/pack/lang").rmdir()
assert str(lang) not in cover("off")
cover("drop")
Path("/run/pack/lang").mkdir()
Path("/run/pack/next").mkdir()
cover("on")
st = lang.lstat()
lang.unlink()
lang.symlink_to("/run/pack/next")
os.utime(lang, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
said = cover("off")
assert f"in memory only, changed: {lang}" in said and os.readlink(lang) == "/run/pack/lang", said
cover("drop")

# A retarget outside the copies must trip the card check even with equal length and time.
real = D / "Bird/runtime/link"
real.symlink_to("/run/pack/lang")
cover("on")
st = real.lstat()
real.unlink()
real.symlink_to("/run/pack/next")
os.utime(real, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
said = cover("off", code=3)
assert f"ON THE CARD, changed: {real}" in said, said
cover("drop")
real.unlink()

# A program that writes where nothing is covered.
cover("on")
put(R / "savestates/x", "a folder that the card lacks")
said = cover("off", code=3)
assert "ON THE CARD, new: /storage/bird-data/ROMS/savestates/x" in said, said
(R / "savestates/x").unlink()
(R / "savestates").rmdir()
cover("drop")

# An existing descriptor can see the real derived index while covered.
# A new timestamp with identical contents is harmless. A same-size change
# with the original timestamp, a symlink or a missing file must trip.
index = D / "Bird/library/address-marks.json"
put(index, "index")
with index.open("r+b") as held:
    cover("on")
    when = os.fstat(held.fileno()).st_mtime_ns + 2_000_000_000
    os.utime(held.fileno(), ns=(when, when))
    assert "timestamp changed, content identical" in cover("off")
    cover("drop")
    cover("on")
    held.write(b"other")
    held.flush()
    os.utime(held.fileno(), ns=(when, when))
    assert f"ON THE CARD, changed: {index}" in cover("off", code=3)
    cover("drop")
directory = os.open(index.parent, os.O_DIRECTORY | os.O_RDONLY)
try:
    cover("on")
    os.unlink(index.name, dir_fd=directory)
    os.symlink("other", index.name, dir_fd=directory)
    assert f"ON THE CARD, changed: {index}" in cover("off", code=3)
    cover("drop")
    cover("on")
    os.unlink(index.name, dir_fd=directory)
    assert f"ON THE CARD, gone: {index}" in cover("off", code=3)
    cover("drop")
finally:
    os.close(directory)

# A card with players of its own is left alone.
(D / "Bird/players").mkdir()
assert "players" in cover("on", code=1)
assert not Path("/run/bird-shadow").exists()
service.stdin.close()
print("PASS trial cover")
