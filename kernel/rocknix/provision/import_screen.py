#!/usr/bin/env python3
"""Tools > Import saves: bring saves over from an old card in the second slot.

The supervisor runs this from the menu with no game running. It mounts each
partition of the TF2 card read-only, finds a muOS, Knulli or ROCKNIX layout,
shows what import_os_saves.py would copy and copies on A. Nothing on the old
card is written and no save on the birdOS card is replaced. The full list
goes to Bird/log/save-import.txt. See docs/DATA_V1.md.
"""
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

# In the system for every card, as the second card uses it too (docs/SECOND_CARD.md).
sys.path.append("/usr/lib/bird-saves")
import import_os_saves as ios

DATA = Path("/storage/bird-data")
# A split build has the first, every build the second.
ROUTES = (Path("/flash/bird/core-routes.tsv"), Path("/flash/bird/run-content.sh"))
REPORT = "Bird/log/save-import.txt"
RUN = Path("/run/bird")
MOUNTS = RUN/"save-import"
TF2 = "4022000.mmc"
NAMES = {"muos": "MUOS", "knulli": "KNULLI", "rocknix": "ROCKNIX"}

# ---- screen and buttons: the same 5x7 font, layout and pad as Tools > Update ----
FONT = bytes.fromhex(
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "00000000000000000000000000000000000808080808006060000000000000003e5149453e00427f4000426151494621"
    "41454b311814127f1027454545393c4a49493001710905033649494936064949291e0000000000000000000000000000"
    "0000000000000000000000020151090600000000007e1111117e7f494949363e414141227f4141221c7f494949417f09"
    "0909013e4149497a7f0808087f00417f41002040413f017f081422417f404040407f020c027f7f0408107f3e4141413e"
    "7f090909063e4151215e7f09192946464949493101017f01013f4040403f1f2040201f3f4038403f6314081463070870"
    "0807615149454300000000000000000000000000000000000000004040404040")
WIDTH, HEIGHT, SCALE = 720, 480, 3
BACKGROUND, TEXT = struct.pack("<I", 0x102040), struct.pack("<I", 0xffffff)
BTN_B, BTN_A = 304, 305
PAIR = {314, 315}  # Select and Start: they leave every question


def wrapped(lines, width=WIDTH//(6*SCALE)):
    """Lines that fit the screen, broken at spaces. A message is never cut off."""
    out = []
    for line in lines:
        while len(line) > width:
            cut = line.rfind(" ", 0, width + 1)
            cut = cut if cut > 0 else width
            out.append(line[:cut])
            line = line[cut:].lstrip(" ")
        out.append(line)
    return out[:HEIGHT//44]


def frame(lines):
    lines = wrapped(lines)
    out = bytearray(BACKGROUND * (WIDTH*HEIGHT))
    advance = 6*SCALE
    top = (HEIGHT - 44*len(lines))//2
    for n, line in enumerate(lines):
        line = line.upper()
        left = (WIDTH - len(line)*advance)//2
        for row in range(7*SCALE):
            at = ((top + 44*n + row)*WIDTH + left)*4
            pixels = b"".join(
                (TEXT if 0 <= ord(c)-32 < 64 and x < 5*SCALE and FONT[(ord(c)-32)*5 + x//SCALE] >> row//SCALE & 1
                 else BACKGROUND) for c in line for x in range(advance))
            out[at:at+len(pixels)] = pixels
    return bytes(out)


class Console:
    def __init__(self, fb="/dev/fb0", inputs=Path("/sys/class/input")):
        self.fb, self.pad, self.left = fb, None, False
        for name in sorted(inputs.glob("event*/device/name")):
            if name.read_text().strip() == "H700 Gamepad":
                self.pad = os.open("/dev/input/"+name.parts[-3], os.O_RDONLY | os.O_NONBLOCK)
                break

    def show(self, *lines):
        with open(self.fb, "r+b", buffering=0) as out:
            out.write(frame(lines))

    def ask(self, *lines, seconds=120):
        """True for A, False for B or no answer. An earlier press never answers."""
        import select
        if self.left:
            return False
        self.show(*lines)
        if self.pad is None:
            return False
        down = set()
        try:
            while os.read(self.pad, 24*64):
                pass
        except BlockingIOError:
            pass
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.pad], [], [], left)[0]:
                break
            data = os.read(self.pad, 24*64)
            for at in range(0, len(data) - 23, 24):
                _, _, kind, code, value = struct.unpack_from("<qqHHi", data, at)
                if kind == 1:
                    (down.add if value else down.discard)(code)
                if down >= PAIR:
                    self.left = True
                    return False
                if kind == 1 and value == 1 and code in (BTN_A, BTN_B):
                    return code == BTN_A
        return False

    def tell(self, *lines):
        self.ask(*lines, "", "PRESS A OR B", seconds=60)


# ---- the old card ----
def partitions(block=Path("/sys/class/block")):
    """TF2 partitions, or the whole card when it has no partition table."""
    disks = [d for d in sorted(block.glob("mmcblk*")) if TF2 in d.resolve().parts and (d/"partition").exists()]
    if not disks:
        disks = [d for d in sorted(block.glob("mmcblk*")) if TF2 in d.resolve().parts and "p" not in d.name[6:]]
    return ["/dev/"+d.name for d in disks]


def mount_old_card(run=subprocess.run, devices=None):
    """Mount every readable TF2 partition read-only; return (mountpoint, kind)."""
    found = []
    for n, device in enumerate(devices if devices is not None else partitions()):
        target = MOUNTS/str(n)
        target.mkdir(parents=True, exist_ok=True)
        for fs, extra in (("exfat", ""), ("vfat", ""), ("ext4", ",noload")):
            # noload: never replay an ext4 journal, which would write the old card.
            if run(["mount", "-t", fs, "-o", "ro,nodev,nosuid,noexec,noatime"+extra, device, str(target)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                break
        else:
            target.rmdir()
            continue
        try:
            found.append((target, ios.detect(target)))
        except ValueError:
            pass
    return found


def unmount_all(run=subprocess.run):
    if MOUNTS.is_dir():
        for target in sorted(MOUNTS.iterdir()):
            run(["umount", str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                target.rmdir()
            except OSError:
                pass


def write_report(data, report):
    path = data/REPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".save-import.tmp")
    with tmp.open("w") as out:
        out.write("\n".join(ios.lines(report)) + "\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)


def count(report, *statuses):
    return sum(len(report.items.get(s, [])) for s in statuses)


def session(console, data, sources, routes, index, run=None):
    """Ask, plan, confirm and copy. Returns the final report."""
    cores, asked = {}, set()
    while True:
        report, imports = ios.plan(data, sources, routes, source_cores=cores, index=index)
        pending = {}
        for item in report.items.get("review", []):
            if item.get("unrecorded") and item["system"].lower() not in asked:
                pending.setdefault(item["system"], [item["core"], 0])[1] += 1
        if not pending:
            break
        for system, (core, n) in sorted(pending.items()):
            asked.add(system.lower())
            # Knulli and ROCKNIX keep no record of the default core, so the owner says.
            if console.ask(f"WHICH {system} CORE WROTE", f"{n} SAVE{'S' if n > 1 else ''} ON THE OLD CARD?",
                           "", f"THIS HANDHELD USES {core}.", f"WAS IT {core}?", "", "A YES   B NO OR NOT SURE"):
                cores[system] = core
    summary = [f"{len(imports)} SAVE{'S' if len(imports) != 1 else ''} TO COPY",
               f"{count(report, 'done')} ALREADY HERE",
               f"{count(report, 'conflict')} KEPT AS THEY ARE ON THIS CARD",
               f"{count(report, 'review', 'ambiguous')} NEED A CHECK",
               "SAVE STATES STAY ON THE OLD CARD"]
    if not imports:
        write_report(data, report)
        console.tell("NOTHING NEW TO COPY", *summary[1:], "LIST IN BIRD/LOG/SAVE-IMPORT.TXT")
        return report
    if not console.ask(*summary, "", "A COPY   B BACK"):
        write_report(data, report)
        return report
    console.show("COPYING SAVES", "DO NOT REMOVE EITHER CARD")
    done = set(ios.apply(data, imports, report, run=run))
    report.items["copied"] = [i for i in report.items.pop("import") if i["dest"] in done]
    write_report(data, report)
    console.tell(f"COPIED {len(done)} SAVE{'S' if len(done) != 1 else ''}",
                 f"{count(report, 'conflict')} KEPT AS THEY ARE ON THIS CARD",
                 f"{count(report, 'review', 'ambiguous')} NEED A CHECK",
                 "LIST IN BIRD/LOG/SAVE-IMPORT.TXT")
    return report


def main():
    console = Console()
    index = ios.load_index()
    lock = index.acquire_lock(index.Paths(DATA, None))
    if lock is None:
        console.tell("THE LIBRARY IS BEING READ", "TRY AGAIN IN A MINUTE")
        return 0
    try:
        ios.profile(DATA)
        routes = ios.read_routes(next((p for p in ROUTES if p.is_file()), ROUTES[-1]))
        console.show("LOOKING FOR AN OLD CARD", "IN THE SECOND SLOT")
        sources = mount_old_card()
        if not sources:
            console.tell("NO OLD CARD FOUND", "PUT A MUOS, KNULLI OR ROCKNIX", "CARD IN THE SECOND SLOT")
            return 0
        console.show("FOUND " + " AND ".join(sorted({NAMES[k] for _, k in sources})), "READING SAVES")
        session(console, DATA, sources, routes, index, RUN)
        return 0
    except (OSError, ValueError) as error:
        print(f"bird import saves: {error}", flush=True)
        console.tell("SAVES WERE NOT IMPORTED", str(error))
        return 1
    finally:
        os.sync()
        unmount_all()
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
