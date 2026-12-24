"""Publish a save with the real exFAT driver, then cut at every set of sector writes."""
# SPDX-License-Identifier: GPL-2.0-or-later
import itertools, os, re, shutil, subprocess, sys, collections, time, glob

def io_thread(root, card):
    """The thread of User-mode Linux that does its disk work: blocked reading the request pipe."""
    pids, todo = [], [root]
    while todo:
        pid = todo.pop()
        for f in glob.glob(f"/proc/{pid}/task/*"):
            tid = int(f.rsplit("/", 1)[1])
            pids.append(tid)
            todo += [int(c) for c in open(f"{f}/children").read().split()]
    free = [t for t in pids if "TracerPid:\t0\n" in open(f"/proc/{t}/status").read()]
    return free
LINUX = os.environ.get("LINUX", "linux")
TRACE = None
NAME_, TO, BEFORE = (os.environ.get("RENAME", "::0")).split(":")
HERE = os.path.dirname(os.path.abspath(__file__))

def guest(card, mode, name="", before=0, on_pause=None):
    cmd = [LINUX, "mem=64M", f"ubd0={card}", "rootfstype=hostfs", f"rootflags={HERE}/root", "rw", "init=/init",
           f"MODE={mode}", f'NAME="{name}"', f"BEFORE={before}", f'TO="{TO}"', "con=null", "con0=fd:0,fd:1", "quiet"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0)
    out = []
    for line in iter(p.stdout.readline, b""):
        line = line.decode(errors="replace").strip()
        out.append(line)
        if line.startswith("AT "):
            on_pause(line[3:], p.pid)
            p.stdin.write(b"\n")
        if line in ("GUEST DONE", "GUEST FAIL"):
            break
    p.wait(timeout=30)
    assert "GUEST DONE" in out, out[-30:]
    return out

def listing(card, name):
    out = guest(card, "list")
    return [tuple(l.split(" ", 3)[1:]) for l in out if l.startswith("FILE ")]

def writes(trace, card):
    """[[(sector, its bytes), ...] | None for a barrier] of the card, in order."""
    out, last = [], None
    hexed = "".join("\\x%02x" % c for c in card.encode())
    for line in open(trace, errors="replace"):
        when = re.match(r"(?:\d+ +)?(\d+\.\d+)", line)
        if when:
            if last and float(when.group(1)) - last > 0.2:
                out.append(None)  # waited, so everything before is on the card
            last = float(when.group(1))
        if card + ">" not in line and hexed + ">" not in line: continue
        m = re.search(r'pwrite64\(\d+<[^>]*>, "([^"]*)", (\d+), (\d+)\)', line)
        if m:
            data = bytes.fromhex(m.group(1).replace("\\x", ""))
            size, at = int(m.group(2)), int(m.group(3))
            assert len(data) == size and size % 512 == 0
            out.append([((at + i) // 512, data[i:i+512]) for i in range(0, size, 512)])
        elif "sync(" in line:
            out.append(None)
    return out

def run(name, before, fsck=False, prefix=False):
    global TRACE
    card = f"{HERE}/card"
    if os.path.exists(card): os.remove(card)
    subprocess.run(["truncate", "-s", "64M", card], check=True)
    subprocess.run(["mkfs.exfat", card], check=True, capture_output=True)
    guest(card, "make", name, before)
    snap, marks = {}, {}
    trace = f"{HERE}/trace"
    tracers = []
    def at(where, pid):
        if where == "staged":
            # UML itself uses ptrace, so only its disk thread is traced.
            tracers.append(subprocess.Popen(["strace", "-qq", "-ttt", *sum((["-p", str(t)] for t in io_thread(pid, card)), []), "-e", "signal=none",
                                             "-e", "trace=pwrite64,fdatasync,fsync", "-xx", "-s", "1048576", "-y", "-o", trace]))
            time.sleep(0.5)
        else:
            time.sleep(0.5)
            tracers[0].terminate(); tracers[0].wait()
        snap[where] = open(card, "rb").read()
    guest(card, "publish", name, before, at)
    a, b = snap["staged"], snap["published"]
    groups = [[]]
    for w in writes(trace, card):
        if w is None: groups.append([])
        else: groups[-1] += w
    groups = [g for g in groups if g]
    check = bytearray(a)
    for g in groups:
        for sector, data in g:
            check[sector*512:sector*512+512] = data
    assert bytes(check) == b, "the trace does not explain the card"
    # Any of the writes since the last barrier may have landed. Later writes of a sector win.
    cuts, done = [], []
    for g in groups:
        for n in range(len(g) + 1):
            picks = [list(g[:n])] if prefix else [list(c) for c in itertools.combinations(g, n)]
            cuts += [done + p for p in picks]
        done += g
    images = []
    for c in cuts:
        image = bytearray(a)
        for sector, data in c:
            image[sector*512:sector*512+512] = data
        images.append(bytes(image))
    images = list(dict.fromkeys(images))
    results = collections.Counter()
    for image in images:
        open(card, "wb").write(image)
        if fsck:
            subprocess.run(["fsck.exfat", "-y", card], capture_output=True)
        files = listing(card, name)
        at_ = [f for f in files if f[2] == name]
        staged = any(f[1] == "N" and f[2].startswith(".bird-save-") for f in files)
        if len(at_) == 1 and at_[0][1] == "N": verdict = "new"
        elif len(at_) == 1 and at_[0][1] == "O": verdict = "old"
        elif not at_: verdict = "MISSING, new left under the temporary name" if staged else "MISSING"
        elif len(at_) > 1: verdict = "two entries of the name"
        else: verdict = "DAMAGED (%s bytes, %s)" % (at_[0][0], at_[0][1])
        if TO:
            whole = [f[2] for f in files if f[2] in (name, TO) and f[:2] == ("32768", "O")]
            verdict = ("old name" if whole == [name] else "new name" if whole == [TO] else
                       "under both names" if len(whole) == 2 else "LOST")
        results[verdict] += 1
        if not TO and image == b: assert verdict == "new", (files, name)
        if not TO and image == a: assert verdict == "old", (files, name)
    print(f"name of {len(name)} characters, {before} states before it{', after fsck' if fsck else ''}"
          f"{', in order' if prefix else ''}: flushes split {[len(g) for g in groups]} writes, "
          f"{sum(results.values())} cards: {dict(results)}", flush=True)

CASES = [(NAME_, int(BEFORE))] if TO else (("Zelda.srm", 0), ("Pokemon - Emerald Version (USA, Europe).srm", 0),
                     ("Zelda.state.auto", 3), ("Pokemon - Emerald Version (USA, Europe).state.auto", 2),
                     ("Pokemon - Emerald Version (USA, Europe).state.auto", 6))
for name, before in CASES:
    run(name, before)
    run(name, before, fsck=True)
    run(name, before, fsck=True, prefix=True)
