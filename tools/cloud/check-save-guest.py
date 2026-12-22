#!/usr/bin/env python3
"""Cut a virtual SD guest at real RAW bird-save publisher boundaries.

Uses only freshly formatted regular files, an existing serial cut runner and
read-only host filesystem checks. This is not a physical SD/media-cache or
RetroArch/RZIP test. A failure is reported, never automatically repaired.
"""
import argparse
import importlib
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SIZE = 64 << 20
PREFIX = "bird-save-boundary-fixture/"
BATTERY = PREFIX + "fixture.srm"
STATE = PREFIX + "fixture.state.auto"
MARKER = PREFIX + "fixture.marker"
SENTINELS = {"profile/settings.txt": b"volume=42\n", "profile/other.srm": b"other game\n"}
FILESYSTEMS = {"exfat": (["mkfs.exfat"], ["fsck.exfat", "-n"]),
               "ext4": (["mkfs.ext4", "-q", "-F"], ["e2fsck", "-fn"])}

INIT = r"""#!/bin/busybox sh
set -e
/bin/busybox --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
i=0
until [ -b /dev/mmcblk0 ]; do
    i=$((i+1)); [ "$i" -lt 100 ]; usleep 100000
done
# Raw superfloppy, not the deployed birdOS partition layout.
[ "$(cat /sys/class/block/mmcblk0/size)" = 131072 ]
stage= fs= cut=-1 b=0 s=0
for a in $(cat /proc/cmdline); do
    case "$a" in stage=*) stage=${a#*=};; cut=*) cut=${a#*=};; fs=*) fs=${a#*=};; b=*) b=${a#*=};; s=*) s=${a#*=};; esac
done
case "$fs" in exfat|ext4) ;; *) exit 1;; esac
# The small guest can start at epoch zero without RTC. A normal filesystem
# unlink must have a nonzero dtime, and FAT needs an in-range timestamp.
date -u -s "2026-12-22 00:00:00" >/dev/null
# Mount normally on restart, including ext4 journal replay; no fsck repair.
mount -t "$fs" -o rw,noatime /dev/mmcblk0 /data
case "$stage" in
    seed) cp -r /profile /data/; /save-boundary /data seed;;
    probe|retry) /save-boundary /data publish; b=1; s=1;;
    cut) /save-boundary /data publish "$cut"; exit 1;;
    inspect) ;; *) exit 1;;
esac
/save-boundary /data verify "$b" "$s"
(cd /data; find . -type f -exec sha256sum {} +) | sed 's/^/SAVE_FILE /'
umount /data
sync
echo SAVE_GUEST_OK
poweroff -f
"""


def lines(log):
    return log.replace("\r", "").splitlines()


def checked_steps(log, cut=None):
    """Only a complete exact marker sequence counts, including a cut's step."""
    rows = lines(log)
    assert rows.count("SAVE_CUT") == (cut is not None), "missing/extra cut marker"
    steps = []
    for row in rows:
        if row.startswith("SAVE_STEP "):
            _, index, operation, phase = row.split()
            assert int(index) == len(steps) and phase in ("before", "after"), row
            steps.append((operation, phase))
    assert steps, "no observed boundaries"
    if cut is None:
        assert len(steps) % 2 == 0, steps
    else:
        assert len(steps) == cut + 1, (len(steps), cut)
        assert rows.index("SAVE_CUT") > max(i for i, row in enumerate(rows)
                                            if row.startswith("SAVE_STEP "))
        assert "SAVE_GUEST_OK" not in rows and not any(
            row.startswith("SAVE_VERIFIED ") for row in rows), "cut continued"
    for i, (operation, phase) in enumerate(steps):
        assert phase == ("before" if i % 2 == 0 else "after"), steps
        if i % 2:
            assert operation == steps[i-1][0], steps
    return steps


def commits(log):
    rows = lines(log)
    b, s = "SAVE_BATTERY_COMMITTED", "SAVE_STATE_COMMITTED"
    assert rows.count(b) <= 1 and rows.count(s) <= 1
    if s in rows:
        assert b in rows and rows.index(b) < rows.index(s)
    if "SAVE_CUT" in rows:
        for mark in (b, s):
            assert mark not in rows or rows.index(mark) < rows.index("SAVE_CUT")
    return int(b in rows), int(s in rows)


def expected_commits(probe, stop):
    prefix = []
    for row in lines(probe):
        if row.startswith(f"SAVE_STEP {stop} "):
            return commits("\n".join(prefix))
        prefix.append(row)
    raise AssertionError(f"probe missing boundary {stop}")


def digest_inventory(log):
    found = {}
    for row in lines(log):
        if row.startswith("SAVE_FILE "):
            sha, name = row[len("SAVE_FILE "):].split("  ", 1)
            name = name.removeprefix("./")
            assert re.fullmatch(r"[0-9a-f]{64}", sha) and name not in found, row
            found[name] = sha
    assert found, "no file inventory"
    return found


def generations(log):
    rows = [row for row in lines(log) if row.startswith("SAVE_VERIFIED ")]
    assert len(rows) == 1, rows
    match = re.fullmatch(r"SAVE_VERIFIED battery=([01]) state=([01])", rows[0])
    assert match, rows
    b, s = map(int, match.groups())
    assert s <= b, "new state with old battery"
    return b, s


def verify(log, old, new, minimum, *, allow_temp=False):
    b, s = generations(log)
    assert b >= minimum[0] and s >= minimum[1], (minimum, (b, s))
    got = digest_inventory(log)
    temp = {}
    if allow_temp:
        for name in list(got):
            if re.fullmatch(re.escape(PREFIX) + r"\.bird-save-[A-Za-z0-9]{6}", name):
                temp[name] = got.pop(name)
    expected = dict(old)
    expected[BATTERY] = (new if b else old)[BATTERY]
    expected[STATE] = (new if s else old)[STATE]
    assert got == expected, ("unexpected/missing/changed data", got, expected)
    return (b, s), temp


def fsck(fs, card):
    """No repair options. Report the actual pre-recovery diagnostic separately."""
    result = subprocess.run([*FILESYSTEMS[fs][1], str(card)], capture_output=True, text=True)
    print(f"{fs} read-only fsck exit={result.returncode}\n{result.stdout}{result.stderr}", flush=True)
    return result.returncode


class Guest:
    def __init__(self, work, kernel, busybox):
        self.grow = importlib.import_module("check-grow-guest")
        rescue = importlib.import_module("check-rescue-guest")
        self.work, self.kernel, self.root = work, kernel, work / "root"
        for folder in ("bin", "dev", "proc", "sys", "data", "profile"):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(busybox, self.root / "bin/busybox")
        for path, data in SENTINELS.items():
            (self.root / path).write_bytes(data)
        (self.root / "init").write_text(INIT)
        (self.root / "init").chmod(0o755)
        self.grow.run("aarch64-linux-gnu-gcc", "-static", "-std=c11", "-D_GNU_SOURCE", "-Wall",
            "-Wextra", "-Werror", ROOT / "tools/cloud/check-save-boundary.c",
            "-o", self.root / "save-boundary")
        rescue.Guest.archive(self)

    def boot(self, card, stage, *, fs, cut=-1, minimum=(0, 0)):
        return self.grow.boot(self.kernel, self.work, card, stage, cut,
                         extra=f"fs={fs} b={minimum[0]} s={minimum[1]}",
                         cut_marker=b"SAVE_CUT", ok_marker="SAVE_GUEST_OK")


def matrix(guest, fs, limit):
    seed = guest.work / f"seed-{fs}.img"
    trial = guest.work / "trial.img"
    with seed.open("xb") as f:
        f.truncate(SIZE)
    guest.grow.run(*FILESYSTEMS[fs][0], seed)
    seeded = guest.boot(seed, "seed", fs=fs)
    old = digest_inventory(seeded)
    assert generations(seeded) == (0, 0)
    assert set(old) == {BATTERY, STATE, MARKER, *SENTINELS}
    assert all(old[name] == hashlib.sha256(data).hexdigest() for name, data in SENTINELS.items())
    assert fsck(fs, seed) == 0
    guest.grow.sparse_copy(seed, trial, 0, SIZE)
    probe = guest.boot(trial, "probe", fs=fs)
    steps = checked_steps(probe)
    assert commits(probe) == generations(probe) == (1, 1)
    new = digest_inventory(probe)
    assert all(new[path] != old[path] for path in (BATTERY, STATE))
    verify(probe, old, new, (1, 1))
    verify(guest.boot(trial, "inspect", fs=fs, minimum=(1, 1)), old, new, (1, 1))
    assert fsck(fs, trial) == 0
    count = len(steps) if limit is None else min(limit, len(steps))
    print(f"{fs}: {count}/{len(steps)} selected boundaries", flush=True)
    failures = []
    for stop in range(count):
        try:
            guest.grow.sparse_copy(seed, trial, 0, SIZE)
            cut = guest.boot(trial, "cut", fs=fs, cut=stop)
            assert checked_steps(cut, stop) == steps[:stop+1], "cut differs from probe"
            minimum = commits(cut)
            assert minimum == expected_commits(probe, stop), "cut lost/added commit markers"
            pre = fsck(fs, trial)
            seen, temp = verify(guest.boot(trial, "inspect", fs=fs, minimum=minimum),
                                old, new, minimum, allow_temp=True)
            post = fsck(fs, trial)
            retried = guest.boot(trial, "retry", fs=fs)
            assert commits(retried) == (1, 1)
            _, retry_temp = verify(retried, old, new, (1, 1), allow_temp=True)
            assert all(temp.get(name) == sha for name, sha in retry_temp.items()), "retry introduced staging data"
            _, readback_temp = verify(guest.boot(trial, "inspect", fs=fs, minimum=(1, 1)),
                                      old, new, (1, 1), allow_temp=True)
            assert readback_temp == retry_temp, "readback changed staging data"
            final = fsck(fs, trial)
            print(f"{fs} cut={stop} {steps[stop]} committed={minimum} seen={seen} "
                  f"staging={temp} after-retry-staging={retry_temp} fsck={pre}/{post}/{final}", flush=True)
            # An interrupted mounted volume may report dirty or journal replay
            # needed before normal recovery. Require clean after unmount and retry.
            assert post == final == 0, "filesystem not clean after normal recovery"
        except (AssertionError, OSError, subprocess.SubprocessError) as exc:
            failures.append(stop)
            print(f"FAIL {fs} cut={stop}: {exc}", flush=True)
    seed.unlink()
    trial.unlink()
    print(f"{fs}: {count-len(failures)}/{len(steps)} recovered; failed={failures}", flush=True)
    return not failures, count == len(steps)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel", type=Path, help="uncompressed AArch64 Image")
    p.add_argument("busybox", type=Path, help="static AArch64 BusyBox")
    p.add_argument("--filesystems", nargs="+", choices=FILESYSTEMS, default=list(FILESYSTEMS))
    p.add_argument("--max-cuts", type=int, help="partial smoke only")
    p.add_argument("--work-parent", type=Path, default=ROOT / "kernel/work")
    a = p.parse_args()
    if a.max_cuts is not None and a.max_cuts < 0:
        p.error("max-cuts must be nonnegative")
    a.work_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="save-guest-", dir=a.work_parent) as d:
        guest = Guest(Path(d), a.kernel.resolve(), a.busybox.resolve())
        outcomes = [matrix(guest, fs, a.max_cuts) for fs in dict.fromkeys(a.filesystems)]
    assert all(ok for ok, _ in outcomes), "one or more save cuts failed"
    print("PASS full RAW guest cuts" if all(full for _, full in outcomes) and
          set(a.filesystems) == set(FILESYSTEMS) else "PARTIAL RAW guest cuts")


if __name__ == "__main__":
    main()
