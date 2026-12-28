#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The memory card at 1.8 V in the emulated board, with planted faults (docs/CARD_1V8.md).

    check-card-1v8.py QEMU IMAGE DTB [WORD...]

QEMU has the h700 machine with h700-card-1v8.patch, IMAGE is the uncompressed kernel built
with card_1v8=1 (tools/cloud/README.md). Every case starts Linux on a card of its own, reads
and writes while the card is switched, and then looks at three things: what the kernel says
the card runs at, what the board saw, and every byte that was ever reported as stored, once in
the guest and once here in the card's file. Needs mkfs.exfat and fsck.exfat. A WORD picks the
cases with it in their name. JOBS cases run side by side (3). LOG=DIR keeps the consoles.
LIMIT is the longest a case may take in seconds (100), for a kernel with bug checkers (debug-kernel/).
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
MB = 1 << 20
BASE, STILL, SLOT, SLOTS = MB, 16 * MB, 65536, 256
NOTE = BASE + STILL + SLOT * SLOTS
FILES = NOTE + MB
SIZE = 128 * MB
WORK = "mount,load,more:5,switch:{0},more:30,state,stop,check,state"
MASK = 0xFFFFFFFF


def case(fault, do, state, **want):
    return dict(fault=fault, do=do, state=state, **want)


# Each case: what is planted, what the guest does, and the last state it has to report.
# rules: lines that begin with BAD are allowed. switch: what the switch itself has to say.
DOWN = r"off 50000000 "
# A card that went to 1.8 V stays there without a power cut, and so do the pins, at 50 MHz.
STAYS = ", pins at 1.8 V"
UP = {"sdr50": r"sdr50 100000000 ready", "sdr104": r"sdr104 150000000 ready"}
CASES = {
    "nobody asks": case("card=18", "mount,load,more:20,stop,check,state", DOWN + "-", board="-supply|-asked"),
    # A restart before this start left the card at 1.8 V. It gets its pins, whether a speed is asked for or not.
    "follow a card at 1.8 V": case("card=18", "mount,load,more:5,switch:follow,more:20,stop,check,state", DOWN + "followed" + STAYS,
                                   switch="done", board="supply 1.8"),
    "follow a card at 3.3 V": case("on", "mount,load,more:5,switch:follow,more:20,stop,check,state", DOWN + "-",
                                   switch="done", board="-supply|-asked"),
    "follow a card with a wrong list": case("liar=1", "mount,load,more:5,switch:follow,more:20,stop,check,state", DOWN + "at 3.3 V",
                                            switch="done", board="-supply"),
    "follow, and then a speed": case("card=18", "mount,load,switch:follow,more:5,switch:sdr104,more:20,stop,check,state", UP["sdr104"],
                                     switch="done"),
    "follow after a restart": case("on", "mount,load,switch:sdr104,more:5,restart,switch:follow,load,more:10,stop,check,state",
                                   DOWN + "followed" + STAYS, switch="done", starts=2),
    "follow after a sleep": case("on", "mount,switch:sdr104,load,more:5,sleep:freeze,switch:follow,more:10,stop,check,state",
                                 DOWN + "followed" + STAYS, switch="done", board="supply 3.3"),
    "follow after an error": case("fail=rcrc@20", "mount,load,switch:sdr50,more:20,switch:follow,more:5,stop,check,state",
                                  DOWN + "error" + STAYS, switch="done"),
    # A card at 1.8 V hears 3.3 V pins until a reset of its own doesn't bring it back: both voltages have to be tried.
    "not asked, and the pins stop reaching it": case("card=18,turns=40", "mount,load,more:20,stop,check,state", DOWN + "-" + STAYS,
                                                     board="supply 1.8"),
    "the same after a restart": case("turns=60", "mount,load,switch:sdr104,more:5,restart,load,more:20,stop,check,state",
                                     DOWN + "-" + STAYS, starts=2),
    "the same in a sleep": case("turns=1", "mount,switch:sdr104,load,more:5,sleep:freeze,more:10,stop,check,state", DOWN + "asked" + STAYS),
    "the same after a switch that seemed refused": case("cmd11=noirq,turns=60", WORK.format("sdr104"), DOWN + "refused" + STAYS),
    # A card that is heard at the fixed point with room to both sides isn't searched. Only the search uses the last delay.
    "sdr50 at the fixed point": case("eye=50:60,step=30", WORK.format("sdr50"), UP["sdr50"], switch="done", board="-SAMP 000000bc"),
    "sdr104 at the fixed point": case("eye=50:60,step=30", WORK.format("sdr104"), UP["sdr104"], switch="done", board="-SAMP 000000bc"),
    "sdr104 beside the fixed point": case("eye=30:50,step=30", WORK.format("sdr104"), UP["sdr104"], switch="done", board="SAMP 000000bc"),
    "the window leaves the fixed point": case("eye=50:60,step=30,eye2=15:20@60", WORK.format("sdr104"), DOWN + "error" + STAYS, board="-SAMP 000000bc"),
    "sdr104 on a slower card": case("modes=7", WORK.format("sdr104"), UP["sdr50"], switch="done"),
    # Three points wide at 150 MHz: it would work today and not when the handheld is warm.
    "sdr104 with a narrow window": case("eye=62:12", WORK.format("sdr104"), DOWN + "tuning" + STAYS, board="supply 1.8"),
    "sdr104 with a window at the edge": case("eye=108:40", WORK.format("sdr104"), UP["sdr104"], switch="done"),
}
for speed, up in UP.items():
    work = WORK.format(speed)
    CASES.update({f"{speed} {name}": how for name, how in {
        "good card": case("on", work, up, switch="done"),
        "left at 1.8 V": case("card=18", work, up, switch="done", board="is there already"),
        "card without 1.8 V": case("offer=0", work, DOWN + "no 1.8 V"),
        "card with DDR50 only": case("modes=0x13", work, DOWN + "no 1.8 V" + STAYS),
        "command 11 refused": case("cmd11=refuse", work, DOWN + "refused"),
        "lines stay high": case("cmd11=nolow", work, DOWN + "refused"),
        "no interrupt": case("cmd11=noirq", work, DOWN + "refused"),
        "done said twice": case("cmd11=echo", work, up, switch="done", board="once more"),
        "lines stay low": case("low=2", work, DOWN + "refused"),
        "deaf for a while": case("cmd11=noirq,mute=3", work, DOWN + "refused"),
        "deaf at 3.3 V": case("eye=80:1,deaf33=1", work, DOWN + "tuning" + STAYS),
        "pins stuck": case("pins=stuck", work, DOWN + "refused"),
        "pins blind": case("pins=blind", work, DOWN + "refused"),
        "no reading point": case("eye=50:0", work, DOWN + "tuning" + STAYS),
        "bad reads later": case("fail=rcrc@20", work, DOWN + "error" + STAYS),
        "bad writes later": case("fail=wcrc@20", work, DOWN + "error" + STAYS),
        "silence later": case("fail=resp@30", work, DOWN + "error" + STAYS),
        "controller hangs": case("fail=hang@30", work, DOWN + "error" + STAYS),
        "card restarts": case("fail=reset@30", work, DOWN + "error"),
        "card restarts after the way back": case("fail=rcrc@20,late=20", work, DOWN + "error"),
        "window moves": case("eye2=15:20@40", work, DOWN + "error" + STAYS),
        "bad reads and deaf at 3.3 V": case("fail=rcrc@20,deaf33=1", work, DOWN + "error" + STAYS),
        "asked back": case("on", f"{work},load,switch:off,more:10,stop,check,switch:{speed},check,state", up),
        "quiet for a while": case("on", f"mount,switch:{speed},wait:300,check,wait:300,load,more:10,stop,check,state",
                                  up, switch="done"),
        "restart": case("on", f"{work},restart,check,state,switch:{speed},check,state", up, switch="done", starts=2),
        "crash": case("on", f"{work},load,more:5,crash,check,state,switch:{speed},check,state", up, switch="done", starts=2),
        "sleep": case("on", f"mount,switch:{speed},load,more:5,sleep:freeze,more:5,stop,check,state,switch:{speed},check,state",
                      up, switch="done", board="supply 3.3"),
        # The host goes away, a pin of port F is taken as if by another driver, and the host comes back.
        "port F taken": case("on", f"switch:{speed},check,unbind,pin:160,wait:200,bind,check,state,switch:{speed},check,state",
                             up, switch="done", board="supply 3.3"),
        "other pins": case("on", f"switch:{speed},pin:200,pin:128,pin:0,load,more:10,stop,check,state", up, switch="done",
                           board="-pins stand 3.3"),
    }.items()})


def mix(x):
    x ^= x >> 16
    x = x * 0x7FEB352D & MASK
    x ^= x >> 15
    x = x * 0x846CA68B & MASK
    return x ^ x >> 16


def sector(number, rnd):
    x = mix(number * 131 + rnd * 7919 & MASK)
    return struct.pack("<128I", number, rnd, *(x + i * 0x01000193 & MASK for i in range(2, 128)))


def make_card(path):
    """A partition table, the still part, empty slots and an exFAT partition."""
    noise = random.Random(18)
    with open(path, "wb") as card:
        card.truncate(SIZE)
        first = bytearray(noise.randbytes(MB))
        first[440:512] = bytes(6) + struct.pack("<4B4BII", 0, 254, 255, 255, 7, 254, 255, 255, FILES // 512,
                                                (SIZE - FILES) // 512) + bytes(48) + b"\x55\xaa"
        card.write(first)
        for number in range(BASE // 512, (BASE + STILL + SLOT * SLOTS) // 512):
            card.write(sector(number, 0))
    part = Path(f"{path}.part")
    with open(part, "wb") as file:
        file.truncate(SIZE - FILES)
    subprocess.run(["mkfs.exfat", part], check=True, stdout=subprocess.DEVNULL)
    with open(path, "r+b") as card:
        card.seek(FILES)
        card.write(part.read_bytes())
    part.unlink()


def look(path, clean):
    """The card's file itself: nobody's cache and no controller in between."""
    wrong = []
    with open(path, "rb") as card:
        card.seek(NOTE)
        rounds = struct.unpack_from("<256I", card.read(4096), 12)
        fresh = clean.open("rb")
        for i, rnd in enumerate((*[None] * (STILL // SLOT), *rounds)):
            at = BASE + i * SLOT
            card.seek(at)
            data = card.read(SLOT)
            fresh.seek(at)
            want = b"".join(sector(at // 512 + n, rnd) for n in (0, 63, 127)) if rnd else fresh.read(SLOT)
            if (b"".join(data[n * 512:n * 512 + 512] for n in (0, 63, 127)) if rnd else data) != want:
                wrong.append(at)
        card.seek(FILES)
        part = Path(f"{path}.part")
        part.write_bytes(card.read())
    fsck = subprocess.run(["fsck.exfat", "-n", part], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    part.unlink()
    return wrong, fsck


def run(qemu, image, dtb, work, clean, name, how):
    where = work / re.sub(r"\W+", "-", name)
    where.mkdir()
    card, out, log = where / "card", where / "serial", where / "board"
    subprocess.run(["cp", "--sparse=always", clean, card], check=True)
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", "stdio",
         "-drive", f"if=sd,index=0,format=raw,file={card}", "-kernel", image, "-dtb", dtb,
         "-initrd", work / "initrd", "-append",
         f"console=ttyS0,115200 rdinit=/init quiet loglevel=5 panic=1 do={how['do']}"],
        env={**os.environ, "H700_1V8": f"log={log},{how['fault']}"}, 
        stdin=subprocess.PIPE, stdout=out.open("wb"))
    text, end = "", time.monotonic() + int(os.environ.get("LIMIT", 100))
    try:
        while "\nEND" not in text and time.monotonic() < end and guest.poll() is None:
            time.sleep(0.2)
            text = out.read_text(errors="replace").replace("\r", "")
            if "sleep" in how["do"] and "\nstate: " in text and guest.poll() is None:
                guest.stdin.write(b"x")     # a key on the console wakes a sleeping guest
                guest.stdin.flush()
    finally:
        guest.kill()
        guest.wait()
    board = log.read_text()
    faults = []
    if "\nEND" not in text:
        faults.append("no end")
    states = re.findall(r"^state: (.*)$", text, re.M)
    if not states or not re.fullmatch(how["state"], states[-1]):
        faults.append(f"state {states[-1:]}, not {how['state']}")
    switches = re.findall(r"^switch \S+ (.*?), ([\d.]+) ms$", text, re.M)
    if "switch" in how and any(said != how["switch"] for said, _ in switches):
        faults.append(f"switch {switches}")
    checks = re.findall(r"^check: still (\d+) slots (\d+) files (\d+) errors (\d+)", text, re.M)
    if len(checks) != how["do"].count("check") or any(any(map(int, c)) for c in checks):
        faults.append(f"data in the guest {checks}")
    loads = re.findall(r"^load: .*wrong (\d+), read errors (\d+), write errors (\d+), file errors (\d+), refused (\d+)", text, re.M)
    if not loads or any(any(map(int, load)) for load in loads):
        faults.append(f"programs saw {loads}")
    if text.count("\nstart ") + text.startswith("start ") != how.get("starts", 1):
        faults.append("starts")
    if re.search(r"WARNING|BUG|Oops|INFO: task|Kernel panic", text) and "crash" not in name:
        faults.append("the kernel complains")
    for rule in sorted({line.split(" ", 1)[1] for line in board.splitlines() if " BAD " in line}):
        faults.append(rule)
    for wanted in filter(None, how.get("board", "").split("|")):
        if (wanted.lstrip("-") in board) == wanted.startswith("-"):
            faults.append(f"board: {wanted}")
    wrong, fsck = look(card, clean)
    if wrong:
        faults.append(f"the card's file is wrong at {wrong[:4]}")
    if fsck.returncode:
        faults.append("fsck.exfat: " + fsck.stdout[-300:])
    if os.environ.get("LOG"):
        keep = Path(os.environ["LOG"])
        keep.mkdir(exist_ok=True)
        (keep / where.name).write_text(f"{how}\n{text}\n---- board\n{board}")
    card.unlink()
    took = ", ".join(f"{ms} ms" for _, ms in switches)
    return faults, f"{states[-1] if states else '-'}" + (f" (switch {took} emulated)" if took else "")


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    names = [name for name in CASES if not sys.argv[4:] or any(word in name for word in sys.argv[4:])]
    failed = 0
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        work = Path(directory)
        cc = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc"
        subprocess.run([cc, "-O3", "-static", "-pthread", "-Wall", "-o", work / "init", HERE / "card-1v8-guest.c"], check=True)
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\n", cwd=work,
                                 stdout=subprocess.PIPE, check=True).stdout
        (work / "initrd").write_bytes(archive)
        clean = work / "clean"
        make_card(clean)
        with ThreadPoolExecutor(int(os.environ.get("JOBS", 3))) as pool:
            jobs = {name: pool.submit(run, *sys.argv[1:4], work, clean, name, CASES[name]) for name in names}
            for name, job in jobs.items():
                faults, said = job.result()
                failed += bool(faults)
                print(f"{'FAIL' if faults else 'ok  '} {name}: {said}" + "".join(f"\n       {f}" for f in faults), flush=True)
    print(f"{len(names) - failed} of {len(names)} cases")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
