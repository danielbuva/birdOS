#!/usr/bin/env python3
"""Virtual SD write cuts for launcher favorites and simple settings.

No physical device. Reuses the existing grow serial-marker and rescue image
helpers. Requires the same pinned kernel/BusyBox and rootless tools as grow,
plus the host Python used by the actual library indexer.
"""
import argparse
import gzip
import hashlib
import importlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/tests"))
from fat_cut_check import ACCOUNTING, DIRTY, check_cut as check_disposable_cut

grow = importlib.import_module("check-grow-guest")
rescue = importlib.import_module("check-rescue-guest")
run = rescue.run

INIT = r"""#!/bin/busybox sh
set -e
/bin/busybox --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
mkdir -p /storage/bird-data /other
i=0; until [ -b /dev/mmcblk0p2 ]; do
    i=$((i+1)); [ "$i" -lt 100 ]; usleep 100000
done
date -u -s '2026-12-22 00:00:00' >/dev/null
for a in $(cat /proc/cmdline); do
    case $a in stage=*) stage=${a#*=};; cut=*) cut=${a#*=};; fs=*) fs=${a#*=};; writer=*) writer=${a#*=};; esac
done
d=/storage/bird-data
if [ "$stage" = prepare ]; then
    mount -t vfat -o utf8=1 /dev/mmcblk0p1 "$d"
    cp -r /tree/boot/. "$d/"
    umount "$d"
    mount -t exfat /dev/mmcblk0p2 "$d"
    cp -r /tree/data/. "$d/"
    umount "$d"
    echo PREPARED
else
    case "$stage" in inspect|balanced) mode=ro;; *) mode=rw;; esac
    case "$fs" in
        vfat) mount -t vfat -o "$mode,utf8=1,noatime" /dev/mmcblk0p1 "$d"
              mount -t exfat -o ro,noatime /dev/mmcblk0p2 /other ;;
        exfat) mount -t exfat -o "$mode,noatime" /dev/mmcblk0p2 "$d"
               mount -t vfat -o ro,utf8=1,noatime /dev/mmcblk0p1 /other ;;
        *) exit 1 ;;
    esac
    if [ "$writer" = recent ]; then
        # Ordinary launch/read only: no recent power-cut fixture here.
        case "$stage" in
            probe) /state-cut recent -1 ;;
            inspect) /state-cut recent-read -1 ;;
            *) exit 1 ;;
        esac
    elif [ "$writer" = controls ]; then
        # No cuts: the ordinary mode uses real writers, separate reopen,
        # and a read-only acknowledgement if balanced is already selected.
        case "$stage" in
            inspect) /state-cut controls-read -1 ;;
            set) /state-cut controls-set -1 ;;
            clear) /state-cut controls-clear -1 ;;
            balanced) /state-cut controls-balanced -1 ;;
            *) exit 1 ;;
        esac
    elif [ "$stage" != inspect ]; then
        /state-cut "$writer" "$cut"
    fi
    (cd "$d"; find . -type f -exec sha256sum {} +) | sed 's/^/TARGET /'
    (cd /other; find . -type f -exec sha256sum {} +) | sed 's/^/OTHER /'
    umount /other
    umount "$d"
    echo STATE_DONE
fi
sync
poweroff -f
"""

FILES = {"favorites": ("Bird/state/favorites.txt", "Bird/state/favorites.tmp"),
         "menu-dim": ("Bird/state/menu-dim", "Bird/state/menu-dim.new"),
         "power-mode": ("Bird/state/power-mode", "Bird/state/power-mode.new")}
RECENT = "Bird/state/recent.txt"
FSCK_CLASSES = ("clean", DIRTY, ACCOUNTING)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inventory(folder):
    return {p.relative_to(folder).as_posix(): sha(p.read_bytes())
            for p in folder.rglob("*") if p.is_file()}


def fixture(tree, *, recent=None, controls=None):
    card = tree / "data"
    game = card / "ROMS" / "GBA"
    game.mkdir(parents=True)
    titles = [f"G{i:03d}-" + "X"*110 + ".gba" for i in range(80)]
    for i, title in enumerate(titles):
        (game / title).write_bytes(f"fictional {i}".encode())
    paths = [f"/storage/roms/GBA/{name}" for name in titles]
    unresolved = "/storage/roms/GB/Still retained.gb"
    old_favorites = ("\n".join(paths[1:] + [unresolved]) + "\n").encode()
    new_favorites = ("\n".join(paths + [unresolved]) + "\n").encode()
    assert len(old_favorites) > 8192
    # Real host indexer generates the actual compact runtime catalogue.
    run(sys.executable, "-B", ROOT / "bird-library-index.py",
        "--no-normalize", str(card), stdout=subprocess.DEVNULL)
    for name, data in {
        FILES["favorites"][0]: old_favorites,
        FILES["menu-dim"][0]: b"D10",
        FILES["power-mode"][0]: b"performance",
        "bird-config.json": b'{"fixture":"unchanged"}\n',
        "Bird/choices.txt": b"bird-choices 1\n",
        "Saves/disposable.sav": b"original progress",
    }.items():
        p = card / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    changes = {"favorites":sha(new_favorites), "menu-dim":sha(b"D11"),
               "power-mode":sha(b"saver")}
    if recent is not None:
        # Seed a distinct normal recent-list journey; strict writer matrices
        # keep their original fixtures. An empty list starts with no file.
        assert recent in ("old", "empty"), recent
        log = b""
        if recent == "old":
            log = ("\n".join(paths[1:3]) + "\n").encode()
            (card / RECENT).write_bytes(log)
        changes["recent"] = sha(log + ("\n" + paths[0] + "\n").encode())
    if controls is not None:
        assert recent is None and controls in ("absent", "empty"), controls
        # Empty Favorites is a real empty list. Empty setting records are
        # reader-tolerated defaults, not canonical explicit setting values.
        for name, _ in FILES.values():
            if controls == "absent":
                (card / name).unlink()
            else:
                (card / name).write_bytes(b"")
        changes["favorites"] = sha((paths[0] + "\n").encode())
    shutil.copytree(card, tree / "boot")
    return inventory(card), changes


def read_inventory(text, token):
    rows = {}
    for line in text.splitlines():
        if line.startswith(token + " "):
            digest, name = line[len(token)+1:].split("  ", 1)
            name = name.removeprefix("./")
            assert len(digest) == 64 and name not in rows, line
            rows[name] = digest
    return rows


def verify(text, old, new_digest, writer, allow_temp=False, allow_old=False):
    target, tmp = FILES[writer]
    got = read_inventory(text, "TARGET")
    assert read_inventory(text, "OTHER") == old, "untouched volume changed"
    if allow_temp: got.pop(tmp, None)
    actual = got.get(target)
    allowed = {new_digest, old[target]} if allow_old else {new_digest}
    assert actual in allowed, (target, actual, allowed)
    assert got == dict(old, **{target: actual}), "unrelated data changed"
    return actual == new_digest


def verify_recent(text, old, digest, view):
    """Normal recent-list readback: real decoded view plus exact file inventory."""
    got = read_inventory(text, "TARGET")
    assert read_inventory(text, "OTHER") == old, "untouched volume changed"
    want = dict(old)
    if digest is None:
        want.pop(RECENT, None)
    else:
        want[RECENT] = digest
    assert got == want, "ordinary recent-list update changed unexpected bytes"
    rows = [line.split()[1:] for line in text.splitlines()
            if line == "RECENT_VIEW" or line.startswith("RECENT_VIEW ")]
    assert rows == [[str(index) for index in view]], ("recent view", rows, view)


def recent_normal(guest, work, filesystems):
    """Two ordinary launch/reopen journeys; not interruption coverage."""
    trial = work / "recent-trial.img"
    for history, before in (("old", [2, 1]), ("empty", [])):
        tree = work / ("recent-" + history)
        old, changes = fixture(tree, recent=history)
        seed = guest.card("recent-" + history + ".img", tree)
        for fs in filesystems:
            grow.sparse_copy(seed, trial, 0, seed.stat().st_size)
            verify_recent(guest.boot(trial, "inspect", fs=fs, writer="recent"),
                          old, old.get(RECENT), before)
            played = guest.boot(trial, "probe", fs=fs, writer="recent")
            assert "STATE_OK" in played
            assert "STATE_STEP" not in played, "ordinary append must not trace cuts"
            verify_recent(played, old, changes["recent"], [0, *before])
            guest.check_volumes(trial)
            # A separate process opens the persisted history after an
            # orderly boot; Favorites and the rest of both volumes are exact.
            verify_recent(guest.boot(trial, "inspect", fs=fs, writer="recent"),
                          old, changes["recent"], [0, *before])
            print(f"{fs} recent ({history}): normal append and reopen; no cut coverage",
                  flush=True)


def verify_controls(text, other, target, view):
    assert read_inventory(text, "OTHER") == other, "untouched volume changed"
    assert read_inventory(text, "TARGET") == target, "ordinary control bytes changed unexpectedly"
    rows = [line.split()[1:] for line in text.splitlines()
            if line.startswith("CONTROL_VIEW ")]
    assert rows == [[str(value) for value in view]], ("control view", rows, view)
    assert "STATE_OK" in text and "STATE_STEP" not in text


def controls_normal(guest, work, filesystems):
    """No cut coverage: absence, empty-list/default fallback and canonical edits."""
    trial = work / "controls-trial.img"
    for initial in ("absent", "empty"):
        tree = work / ("controls-" + initial)
        old, changes = fixture(tree, controls=initial)
        seed = guest.card("controls-" + initial + ".img", tree)
        fav, dim, power = (FILES[key][0] for key in ("favorites", "menu-dim", "power-mode"))
        selected = dict(old, **{fav: changes["favorites"], dim: sha(b"D10"),
                                power: sha(b"performance")})
        cleared = dict(selected, **{fav: sha(b""), dim: sha(b"D11")})
        del cleared[power]  # balanced is represented by absence, not a blank file
        # View fields: Favorites count, game 0 favorite, menu dim allowed, power mode.
        # The balanced stage acknowledges already-balanced state without pressing
        # the cycle control (which would select performance instead).
        stages = (("inspect", old, (0, 0, 1, 0)), ("balanced", old, (0, 0, 1, 0)),
                  ("set", selected, (1, 1, 0, 1)), ("inspect", selected, (1, 1, 0, 1)),
                  ("clear", cleared, (0, 0, 1, 0)), ("inspect", cleared, (0, 0, 1, 0)),
                  ("balanced", cleared, (0, 0, 1, 0)))
        for fs in filesystems:
            grow.sparse_copy(seed, trial, 0, seed.stat().st_size)
            for stage, want, view in stages:
                verify_controls(guest.boot(trial, stage, fs=fs, writer="controls"),
                                old, want, view)
                if stage in ("set", "clear"):
                    guest.check_volumes(trial)
            print(f"{fs} controls ({initial}): normal edits and reopen; no cut coverage",
                  flush=True)


class Guest(rescue.Guest):
    def __init__(self, work, kernel, busybox):
        self.work = work
        self.root = work / "root"
        self.kernel = work / "Image"
        raw = kernel.read_bytes()
        self.kernel.write_bytes(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
        for folder in ("bin", "dev", "proc", "sys"):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(busybox, self.root / "bin/busybox")
        (self.root / "init").write_text(INIT)
        (self.root / "init").chmod(0o755)
        run("clang", "--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2",
            "-ffreestanding", "-ffunction-sections", "-fdata-sections", "-fno-builtin",
            "-fno-stack-protector", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
            "-fno-ident", "-fvisibility=hidden", "-nostdlib", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-function", "-Wno-unused-variable", "-static", "-fuse-ld=lld",
            "-Wl,--gc-sections,--build-id=none,-e,_start",
            ROOT / "tools/cloud/launcher-state-cut.c", "-o", self.root / "state-cut")
        self.archive()

    def boot(self, card, stage, initrd="initrd", *, fs="vfat", writer="favorites", cut=-1):
        return grow.boot(self.kernel, self.work, card, stage, cut, initrd=initrd,
                         extra=f"fs={fs} writer={writer}", cut_marker=b"STATE_CUT",
                         ok_marker="PREPARED" if stage == "prepare" else "STATE_DONE")

    def observe_fsck(self, card):
        """Observe cut/retry state without normalizing either the card or its copies."""
        with tempfile.TemporaryDirectory(prefix="state-cut-check-", dir=card.parent) as d:
            disks = []
            for name, start, size in (
                ("boot.fat", rescue.FAT_AT, rescue.FAT_SIZE),
                ("data.exfat", rescue.FAT_AT+rescue.FAT_SIZE, rescue.DATA_SIZE),
            ):
                part = Path(d) / name
                grow.sparse_copy(card, part, start, size)
                disks.append(part)
            # The shared proof checks both volumes and accepts only clean
            # images or proven dirty/FSInfo accounting-only changes. Its own
            # second scratch copy may be normalized for proof; these copies
            # and the guest card are never modified by that check.
            result = check_disposable_cut(disks, normalize=False, allow_fsinfo=True)
            assert result in FSCK_CLASSES, result
            return result


def fsck_summary(before, after):
    return ", ".join(f"{kind} before={before[kind]} after={after[kind]}"
                     for kind in FSCK_CLASSES)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel", type=Path)
    p.add_argument("busybox", type=Path)
    p.add_argument("--filesystems", choices=("vfat", "exfat"), nargs="+",
                   default=["vfat", "exfat"])
    p.add_argument("--writers", choices=(*FILES, "recent", "controls"), nargs="+", default=list(FILES),
                   help="select recent or controls separately for ordinary reopen, not cuts")
    p.add_argument("--max-cuts", type=int, help="partial smoke, not full matrix")
    a = p.parse_args()
    if a.max_cuts is not None and a.max_cuts < 0:
        p.error("--max-cuts must be nonnegative")
    normal = [writer for writer in a.writers if writer in ("recent", "controls")]
    if normal and (a.writers != normal or len(normal) != 1 or a.max_cuts is not None):
        p.error("select recent or controls separately without --max-cuts")
    with tempfile.TemporaryDirectory(prefix="bird-state-guest-") as temp:
        work = Path(temp)
        if a.writers == ["recent"]:
            recent_normal(Guest(work, a.kernel, a.busybox), work, a.filesystems)
            print("PASS recent ordinary append and reopen (no cuts)")
            return
        if a.writers == ["controls"]:
            controls_normal(Guest(work, a.kernel, a.busybox), work, a.filesystems)
            print("PASS ordinary controls absent/empty and reopen (no cuts)")
            return
        old, changes = fixture(work / "tree")
        guest = Guest(work, a.kernel, a.busybox)
        seed = guest.card("seed.img", work / "tree")
        trial = work / "trial.img"
        for fs in a.filesystems:
            for writer in a.writers:
                want = changes[writer]
                grow.sparse_copy(seed, trial, 0, seed.stat().st_size)
                probe = guest.boot(trial, "probe", fs=fs, writer=writer)
                assert "STATE_OK" in probe
                verify(probe, old, want, writer)
                guest.check_volumes(trial)
                # Read back after a real, orderly reboot as well.
                verify(guest.boot(trial, "inspect", fs=fs, writer=writer), old, want, writer)
                count = probe.count("STATE_STEP")
                assert count >= 2 and count % 2 == 0, count
                print(f"{fs} {writer}: {count} probe boundaries", flush=True)
                limit = count if a.max_cuts is None else min(count, a.max_cuts)
                before_counts = dict.fromkeys(FSCK_CLASSES, 0)
                after_counts = before_counts.copy()
                for cut in range(limit):
                    grow.sparse_copy(seed, trial, 0, seed.stat().st_size)
                    guest.boot(trial, "cut", fs=fs, writer=writer, cut=cut)
                    before = guest.observe_fsck(trial)
                    before_counts[before] += 1
                    seen = verify(guest.boot(trial, "inspect", fs=fs, writer=writer),
                                  old, want, writer, allow_temp=True, allow_old=True)
                    repaired = guest.boot(trial, "retry", fs=fs, writer=writer)
                    assert "STATE_OK" in repaired
                    # A stale temp can remain after an already-applied edit.
                    # It is not mistaken for committed preferences.
                    verify(repaired, old, want, writer, allow_temp=True)
                    after = guest.observe_fsck(trial)
                    after_counts[after] += 1
                    print(f"{fs} {writer}: cut {cut}/{count-1}, "
                          f"persisted={'new' if seen else 'old'}, "
                          f"pre-retry fsck={before}, post-retry fsck={after}", flush=True)
                print(f"{fs} {writer}: {limit}/{count} boundaries recovered; "
                      f"retry classifications: {fsck_summary(before_counts, after_counts)}",
                      flush=True)
        print("PASS launcher guest cuts" if a.max_cuts is None else "PARTIAL launcher guest cuts")


if __name__ == "__main__":
    main()
