#!/usr/bin/env python3
"""All finished start-up work at once on a handheld, from memory over build 24, against 24's own files. README.md says more.

  kit.py take REPO OUT                       from the unit, reads only: 24's own files, the list of a first game's files, and whether the new programs find their libraries
  kit.py make REPO BOOT OUT                  the archives, from BOOT, the installed build's boot/ tree
  kit.py run REPO PAYLOAD BOOT OUT ARM... [--rounds N]     starts from memory, the arms by turns
  kit.py game-on REPO OUT GB/NAME.gb         before the arms with a game: copies the saves to OUT, keeps Recent and the note.
                                             With PSP/BIRD-TEST.ISO it also puts our own disc on the card
  kit.py game-off REPO OUT                   after them: everything back, and compares
  kit.py compare REPO OUT                    reads only: what is not as before game-on. Once more after the restart that follows game-off
  kit.py report OUT                          medians, each new arm against its old one

`run` calls REPO's kernel/uboot-fast/jump/trial.py for each start: PAYLOAD, BIRD_USB_SLOT and BIRDJUMP_KO are its. A stopped run goes
on where it was. A failed start ends it, and nothing is tried a second time. The build on the card stays as it is: changed files lie
over it in memory, in both arms the same ones, 24's own or the new ones, so the arms differ only in what they try.
"""
import collections, gzip, hashlib, json, re, runpy, shlex, statistics, subprocess, sys, tarfile, tempfile, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
# What lies over the build's files, and where.
OVER = {"bird-init": "usr/lib/systemd/systemd", "bird-scope": "usr/bin/bird-scope", "bird-ready": "usr/bin/bird-ready",
        "bird-crashlog": "usr/bin/bird-crashlog", "first-game": "usr/lib/bird/first-game", "bird-launcher": "flash/bird/bird-launcher",
        "supervisor.sh": "flash/bird/supervisor.sh", "run-content.sh": "flash/bird/run-content.sh",
        "first-frame-prep.sh": "flash/bird/first-frame-prep.sh", "bird-powerstate": "flash/bird/bird-powerstate",
        "bird-usb-link.sh": "flash/bird/bird-usb-link.sh"}
SCRIPTS = ("supervisor.sh", "run-content.sh", "first-frame-prep.sh")
HOOK = "[ ! -x /opt/bird/bird-hand-over ] || exec /opt/bird/bird-hand-over /sysroot "
DISC, RECENT = "bird-data/ROMS/PSP/BIRD-TEST.ISO", "bird-data/Bird/state/recent.txt"
# A position's name begins with the digest of the game's path (tools/system/bird-psp.h).
OURS = ("BIRD-TEST", "ULUS99999", *(hashlib.sha256(b"/storage/" + place + b"/PSP/BIRD-TEST.ISO").hexdigest() for place in (b"roms", b"bird-data/ROMS")))
# Up three times to Recent, A, and A on its first game. ms of Linux's clock, then the button. `press` comes when the shell is there, `soon` as early as
# Recent is there. At 14 s Select + Start leaves the game.
PRESSES = {"press": "600 544 630 544 660 544 700 305 760 305 ", "soon": "250 544 280 544 310 544 345 305 385 305 ", "straight": ""}
LEAVE = "14000 314+315"
# What a start has: 24's own files; everything the supervisor has read, with 24's kernel and three switches; the same with the kernel with five more, its
# reader ahead and /init's hand-over in one program also when the menu has already ended. A start straight into a game starts it beside the shell in both.
SETS = {"now": (), "all": ("new",), "more": ("new", "more"),
        # As `more`, but one process reads a first game's files ahead, as the build has it (console.sh, readers=1).
        "one": ("new", "one"),
        # As `more`, but bird-ready as main has it: a chosen game's own files don't come first. This is build 25.
        "main": ("new", "main"),
        # `main`, and seen.c writes down what was read from the card until the ms in SEEN. Not for times.
        "seen": ("new", "seen"),
        # `main` as somebody has it who is no developer: the USB link with its SSH server, which only a card with our key starts, waits 6 s.
        "owner": ("new", "owner"),
        # A game that never comes: its starter waits 30 s before the sound server. The limit of a start straight into a game ends it after 10 s.
        "held": ("new", "held")}
# A start: what it has, and how the game opens. None: no game. `straight` with 24's own files is 24's Resume Game, with its menu.
ARMS = {name: (has, None) for name, has in SETS.items() if name != "held"}
ARMS |= {f"{kind}-{how}-{name}": (has, how) for kind in ("gb", "psp") for how in PRESSES for name, has in SETS.items()}
SEEN = {"straight": "1480", "soon": "2080", "press": "2080", "": "900"}
SERVICES = {"rocknix-autostart": "applications", "bird-coldplug": "devices", "bird-readahead": "what games share",
            "bird-last-game": "the last game's files", "bird-crashlog": "crash log"}
# The word the switched-off menu leaves in the clock chip for the next start (launcher/bird-straight.h): this build, a game.
WORD = r'''import glob, os, sys
path = glob.glob("/sys/devices/platform/soc/7000000.rtc/nvmem*/nvmem")[0]
fd = os.open(path, os.O_RDWR)
if sys.argv[1] == "set":
    name = [w[13:] for w in open("/proc/cmdline").read().split() if w.startswith("bird_release=")][0]
    h = 2166136261
    for c in name.encode():
        h = ((h ^ c) * 16777619) & 0xffffffff
    os.pwrite(fd, (0x4247 << 16 | ((h ^ h >> 16) & 0xffff)).to_bytes(4, sys.byteorder), 0)
print("word %08x" % int.from_bytes(os.pread(fd, 4, 0), sys.byteorder))
'''
CHECK = ("echo LAB; dmesg | grep -E 'early-press|lab: '; cat /var/log/boot.log | grep '^bird-ready ' | sort -u;"
         " for f in /run/lab/*.txt; do [ ! -e $f ] || sed \"s/^/${f##*/} /\" $f; done; ls /run/bird/card-refuses 2>/dev/null;"
         " dmesg | grep -iE 'exfat|ext4|I/O error|Unknown symbol|disagrees|section size' | tail -20; echo MENU; cat /run/bird/initramfs-launcher.log;"
         " echo CONTENT; cat /storage/bird-data/Bird/log/stock-root-content-latest.log 2>/dev/null; echo AFTER; date +'now %s'; cut -d. -f1 /proc/uptime;"
         " cat /run/bird/first-game 2>/dev/null | sed 's/^/owner /'; tail -n 8 /storage/bird-data/Bird/state/play-log 2>/dev/null | sed 's/^/log /';"
         " find /storage/bird-data/Saves /storage/bird-data/States -type f -newer /run/bird/application-contract-ready | sed 's/^/written /';"
         " for p in /proc/[0-9]*; do case \"$(readlink $p/exe 2>/dev/null)\" in *bird-launcher*) echo menu there; break ;; esac; done; echo WORD; cat >/run/lab-word.py <<'END_OF_WORD'\n"
         + WORD + "END_OF_WORD\npython3 -B /run/lab-word.py read; true")


def stop(why):
    raise SystemExit("kit.py: " + why)


def pieces(archive):
    """Every file of the early archive, the last one of a name wins."""
    at, found = 0, {}
    while at < len(archive):
        if not archive[at]:
            at += 1
            continue
        piece = zlib.decompressobj(31)
        files = piece.decompress(archive[at:])
        at, p = len(archive) - len(piece.unused_data), 0
        while files[p:p + 6] == b"070701":
            size = [int(files[p + 6 + 8 * i:p + 14 + 8 * i], 16) for i in range(13)]
            body = (p + 110 + size[11] + 3) & ~3
            found[files[p + 110:p + 109 + size[11]].decode().removeprefix("./")] = files[body:body + size[6]]
            p = (body + size[6] + 3) & ~3
            while p < len(files) and not files[p]:
                p += 1
    return found


def on_unit(repo, command, data=b"", to=subprocess.PIPE):
    done = subprocess.run([repo / "bird-usb.sh", "ssh", command], input=data, stdout=to, stderr=subprocess.PIPE)
    if done.returncode:
        stop(f"on the unit: {command[:60]}: {done.stderr.decode(errors='replace').strip()[-400:]}")
    return done.stdout


def take(repo, out):
    """24's own files as the unit runs them, and the new list with the blocks of its own SYSTEM (start-blocks.py)."""
    (out / "own").mkdir(parents=True, exist_ok=True)
    if on_unit(repo, "[ ! -e /run/lab ] || echo there"):
        stop("a trial still runs, or /run/lab is there: restart 24 first")
    for name, path in OVER.items():
        data = on_unit(repo, f"cat /{path}")
        if not data:
            stop(f"/{path} is empty")
        (out / "own" / name).write_bytes(data)
        print(f"{name}: {len(data)} bytes" + (f", new {(HERE / 'new' / name).stat().st_size}" if (HERE / "new" / name).is_file() else ""))
    if b"bird-parts" not in (out / "own/bird-init").read_bytes():
        stop("this build has no emulators in parts, the new bird-init was built for one that has")
    for name in ("bird-scope", "bird-crashlog"):
        on_unit(repo, "cat >/run/lab-check && chmod 755 /run/lab-check", (HERE / "new" / name).read_bytes())
        said = on_unit(repo, "/lib/ld-linux-aarch64.so.1 --list /run/lab-check 2>&1; rm /run/lab-check").decode()
        if "not found" in said or "libc.so.6" not in said:
            stop(f"the new {name} does not find its libraries:\n{said}")
    built, script = (out / "own/first-game").read_text(), (HERE / "start-blocks.py").read_bytes()
    gone = on_unit(repo, "sh -s", rb"""sed -nE 's|^([A-Za-z0-9_+-]+ )?(/[^ ]*) [0-9].*|\2|p' /usr/lib/bird/first-game | while read -r p; do [ -e "$p" ] || echo "$p"; done""").decode().split()
    packed = {m[1]: m[0] for m in re.finditer(r"^((?:\S+ )?(/\S+))(?: \d+(?:-\d+)?)+$", built, re.M) if m[2] in gone}
    made = {}
    for which, path in (("old", HERE / "first-game.old.txt"), ("new", HERE / "new/first-game.txt")):
        text = path.read_bytes()
        lines = on_unit(repo, "sh -s", b"cat >/run/lab-blocks.py <<'EOF_OF_IT'\n" + script + b"\nEOF_OF_IT\npython3 -B /run/lab-blocks.py / <<'EOF_OF_IT'\n"
                        + text + b"EOF_OF_IT\nrm /run/lab-blocks.py\n").decode().splitlines()
        # A program in a pack is only there while its pack is attached. Its blocks are those of the build's own list: both name the same program.
        for k, line in enumerate(lines):
            if line in packed:
                lines[k] = packed[line]
                print(f"{which}: {line}: its pack is not attached, blocks from the build's own list")
        made[which] = "".join(line + "\n" for line in lines)
        for asked in text.decode().splitlines():
            line = asked.removesuffix(" linked")
            if line != asked and not asked.startswith("#") and not re.search("^" + re.escape(line) + r"( \d+(-\d+)?)+$", made[which], re.M):
                stop(f"{line} has no blocks in the {which} list")
    if not built.startswith(made["old"]):
        stop("the old list does not come out as this build's own: first-game.txt or a library is another one. Ask before going on")
    (out / "first-game.new").write_text(made["new"] + built[len(made["old"]):])
    print("the list of a first game's files is ready, the old one came out as the build's own")


def new_files(out):
    with tempfile.TemporaryDirectory() as folder:
        for name in SCRIPTS:
            (Path(folder) / name).write_bytes((out / "own" / name).read_bytes())
        done = subprocess.run(["patch", "-p4", "-s", "-F0", "-d", folder], stdin=(HERE / "new/scripts.patch").open("rb"), capture_output=True)
        if done.returncode:
            stop("this build's scripts are not the ones the patch was made for:\n" + (done.stdout + done.stderr).decode())
        new = {name: (Path(folder) / name).read_bytes() for name in SCRIPTS}
    new["first-game"] = (out / "first-game.new").read_bytes()
    new["bird-usb-link.sh"] = (out / "own/bird-usb-link.sh").read_bytes()
    return new | {name: (HERE / "new" / name).read_bytes() for name in OVER if name not in new}


def link_later(text):
    """The developer link's own program, 6 s later. BusyBox is in memory by then."""
    head = b'\tup)\n\t\t[ -s "$KEYS" ] || exit 0\n'
    if text.count(head) != 1:
        stop("bird-usb-link.sh is another one")
    return text.replace(head, head + b"\t\t/usr/bin/busybox sleep 6\n")


def make(repo, boot, out):
    record = runpy.run_path(str(repo / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
    stays_on = runpy.run_path(str(repo / "kernel/uboot-fast/jump/trial.py"))["stays_on"]
    early = (boot / "bird-initramfs.cpio.gz").read_bytes()
    have = pieces(early)
    if "opt/bird/bird-hand-over" not in have:
        stop("this build's early archive has no bird-hand-over")
    init = have["init"].decode()
    if init.count(HOOK) != 1 or "opt/bird/bird-launcher" not in have:
        stop("the early archive is not laid out as this kit knows it")
    if "usr/sbin/bird-ahead" not in have:
        stop("this build's early archive has no bird-ahead")
    if "usr/sbin/bird-tables" in have or '/usr/sbin/bird-tables "$SYSTEM_SOURCE"' not in (boot / "post-flash.sh").read_text():
        stop("this build has bird-tables already, or its post-flash.sh does not call it")
    init = init.replace(HOOK, "/lab/lay /sysroot || printf 'lab: failed\\n' >/sysroot/dev/kmsg\n" + HOOK)
    own, new = {name: (out / "own" / name).read_bytes() for name in OVER}, new_files(out)
    print("the same in both:", *(name for name in OVER if own[name] == new[name]))
    for every, files in (("now", own), ("all", new), ("more", new), ("one", new | {"bird-ready": (HERE / "new/bird-ready-1").read_bytes()}),
                         ("main", new | {"bird-ready": (HERE / "new/bird-ready-main").read_bytes()}),
                         ("seen", new | {"bird-ready": (HERE / "new/bird-ready-main").read_bytes()}),
                         ("owner", new | {"bird-ready": (HERE / "new/bird-ready-main").read_bytes(), "bird-usb-link.sh": link_later(own["bird-usb-link.sh"])}),
                         ("held", new | {"bird-scope": (HERE / "new/bird-scope-held").read_bytes()})):
        for how in ("", *PRESSES):
            more = record("init", init.encode(), 0o100755) + record("lab", b"", 0o40755) + record("lab/lay", (HERE / "bin/lay").read_bytes(), 0o100755)
            more += record("lab/list", "".join(f"{n} {path}\n" for n, path in enumerate(OVER.values())).encode())
            for n, name in enumerate(OVER):
                more += record(f"lab/{n}", files[name], 0o100755)
            more += record("opt/bird/bird-launcher", (HERE / "new/bird-launcher-early").read_bytes() if every != "now" else have["opt/bird/bird-launcher"], 0o100755)
            if every != "now":
                more += record("usr/sbin/bird-tables", (HERE / "new/bird-tables").read_bytes(), 0o100755)
            if every in ("held", "more", "one", "main", "seen", "owner"):
                more += record("opt/bird/bird-hand-over", (HERE / "new/bird-hand-over").read_bytes(), 0o100755)
            if every in ("more", "one", "main", "seen", "owner"):     # it does not ask for the map of free space, which this kernel reads later
                more += record("usr/sbin/bird-ahead", (HERE / "new/bird-ahead-more").read_bytes(), 0o100755)
            start, tools = "", []
            if how:
                start = ("game.txt game-start 16 watch retroarch ppsspp PPSSPPSDL bird-kiosk\n"
                         f"press.txt early-press /dev/input/event4 {PRESSES[how]}{LEAVE}\n")
                tools = ["game-start", "early-press"]
            if every == "seen":
                start += f"seen.log seen {SEEN[how]} /run/lab/blocks.txt\n"
                tools.append("seen")
            if start:
                more += record("lab/start", start.encode())
                for name in tools:
                    more += record("lab/" + name, (HERE / "bin" / name).read_bytes(), 0o100755)
            base = stays_on(early)
            path = out / f"{how or 'plain'}-{every}.cpio.gz"
            path.write_bytes(base + bytes(-len(base) % 4) + gzip.compress(more + record("TRAILER!!!"), mtime=0))
            print(path.name, path.stat().st_size, "bytes")


def state(repo, *words, data=b"", to=subprocess.PIPE):
    """state.py on the unit. It goes there first, because its input is the file's."""
    on_unit(repo, "cat >/run/lab-state.py", (HERE / "state.py").read_bytes())
    return on_unit(repo, "python3 -B /run/lab-state.py " + shlex.join(words), data, to)


def resume_kit(repo, *words):
    on_unit(repo, "cat >/run/lab-resume.sh", (HERE / "resume-kit.sh").read_bytes())
    print(on_unit(repo, "sh /run/lab-resume.sh " + shlex.join(words)).decode().strip())


def digests(tar):
    """What the copy holds, by content."""
    found = {}
    for m in tar:
        if m.isfile():
            seen, f = hashlib.sha256(), tar.extractfile(m)
            while part := f.read(1 << 20):
                seen.update(part)
            found[m.name] = seen.hexdigest()
    return found


def kept(out, kind=None):
    """The folder with the copy of the game in force, or of the last one of its kind."""
    if kind is None:
        there = [p for p in (out / "gb-before", out / "psp-before") if (p / "before.json").exists() and not (p / "back").exists()]
        if len(there) != 1:
            stop("no game-on is in force")
        return there[0]
    return out / f"{kind}-before"


def game_on(repo, out, game):
    kind = "psp" if game == "PSP/BIRD-TEST.ISO" else "gb" if re.fullmatch(r"GB[C]?/[^ /]+", game) else stop("PSP/BIRD-TEST.ISO or a Game Boy game without spaces in its name")
    if [p for p in (out / "gb-before", out / "psp-before") if (p / "before.json").exists() and not (p / "back").exists()]:
        stop("a game-on is still in force: game-off first")
    here = out / f"{kind}-before"
    if here.exists():
        stop(f"{here} holds a copy of the saves already, and it stays")
    here.mkdir(parents=True)
    before = json.loads(state(repo, "look"))
    if [p for p in before if any(o in p for o in OURS)]:
        stop("our disc or a save of it is on the card already")
    names = sorted(p for p, (_, _, digest) in before.items() if digest)
    with open(here / "saves.tar.new", "wb") as copy:
        state(repo, "copy", data=b"".join(p.encode(errors="surrogateescape") + b"\0" for p in names), to=copy)
    with tarfile.open(here / "saves.tar.new") as tar:
        whole = digests(tar)
    wrong = [p for p in names if whole.get(p) != before[p][2]]
    if wrong:
        stop(f"the copy is not whole, nothing was changed: {wrong[:5]}")
    (here / "saves.tar.new").rename(here / "saves.tar")
    (here / "before.json").write_text(json.dumps(before))
    print(f"{len(names)} files copied to {here / 'saves.tar'}, {(here / 'saves.tar').stat().st_size} bytes, compared.")
    for top, n in collections.Counter("/".join(p.split("/")[:3]) if p.startswith("bird-data/ROMS/") else "/".join(p.split("/")[:2]) for p in names).most_common():
        print(f"  {n:6} {top}")
    if kind == "psp":
        state(repo, "put", DISC, "0", data=(HERE / "BIRD-TEST.ISO").read_bytes())
    resume_kit(repo, "keep", game)
    if kind == "psp":
        resume_kit(repo, "press")
        print("Our disc is on the card and alone in Recent. Now restart 24 as usual and wait half a minute in the menu, so the list of games learns of it.")


def compare(repo, out, here=None):
    """Reads only. What is not as it was before game-on."""
    here = here or max((p for p in (out / "gb-before", out / "psp-before") if (p / "before.json").exists()), key=lambda p: (p / "before.json").stat().st_mtime, default=None)
    if not here:
        stop("no game-on in this folder")
    before, now = json.loads((here / "before.json").read_text()), json.loads(state(repo, "look"))
    changed = [p for p, (size, date, digest) in before.items() if p not in now or (now[p][2] != digest if digest else now[p][:2] != [size, date])]
    new = [p for p in now if p not in before]
    print(f"{here.name}: {sum(1 for v in before.values() if v[2])} files that games write compared by content, {sum(1 for v in before.values() if not v[2])} others by size and date.",
          "All as before." if not changed else "Not as before:", *changed, sep="\n  ")
    print("new since then, to look at:" if new else "no new files", *new, sep="\n  ")
    return bool(changed)


def game_off(repo, out):
    """Everything as before game-on. May run again, also after a restart: then it only puts back what differs."""
    there = [p for p in (out / "gb-before", out / "psp-before") if (p / "before.json").exists() and not (p / "back").exists()]
    here = there[0] if there else max((p for p in (out / "gb-before", out / "psp-before") if (p / "before.json").exists()), key=lambda p: (p / "before.json").stat().st_mtime, default=None)
    if not here:
        stop("no game-on in this folder")
    if there:
        resume_kit(repo, "back")
        (here / "back").write_text("")
    before, now = json.loads((here / "before.json").read_text()), json.loads(state(repo, "look"))
    ours = [p for p in now if p not in before and any(o in p for o in OURS)]
    if ours:
        state(repo, "drop", *ours)
    print("taken away:" if ours else "nothing of ours was there", *ours, sep="\n  ")
    with tarfile.open(here / "saves.tar") as tar:
        for path in sorted(p for p, (_, _, digest) in before.items() if digest and (p not in now or now[p][2] != digest)):
            state(repo, "put", path, str(before[path][1]), data=tar.extractfile(path).read())
            print("put back:", path)
    return compare(repo, out, here)


def run(repo, payload, boot, out, arms, rounds):
    if not arms or [a for a in arms if a not in ARMS]:
        stop("arms: " + " ".join(ARMS))
    if any(ARMS[a][1] for a in arms) and not all(a.startswith(kept(out).name.split("-")[0] + "-") for a in arms):
        stop("these arms go with another game than the one game-on was for")
    for n in range(rounds or (5 if ARMS[arms[0]][1] else 8)):
        for arm in arms[::-1 if n % 2 else 1]:
            has, how = ARMS[arm]
            here = out / f"{n:02}-{arm}"
            if (here / "sample.json").is_file() and (here / "lab.txt").is_file():
                continue
            if here.exists():
                stop(f"{here} is there but not whole: that start failed. Look at it first.")
            if how:
                resume_kit(repo, "resume" if how == "straight" else "press")
            if how == "straight" and has:
                on_unit(repo, "cat >/run/lab-word.py", WORD.encode())
                print(on_unit(repo, "python3 -B /run/lab-word.py set").decode().strip())
            every = next((e for e in ("more", "one", "main", "seen", "owner", "held") if e in has), "all" if has else "now")
            kernel = {"now": [], "all": ["--kernel", HERE / "new/KERNEL.zst"],
                      "held": ["--kernel", HERE / "new/KERNEL.zst"], "more": ["--kernel", HERE / "new/KERNEL-more.zst"],
                      "one": ["--kernel", HERE / "new/KERNEL-more.zst"], "main": ["--kernel", HERE / "new/KERNEL-more.zst"],
                      "seen": ["--kernel", HERE / "new/KERNEL-more.zst"], "owner": ["--kernel", HERE / "new/KERNEL-more.zst"]}[every]
            command = [sys.executable, "-B", repo / "kernel/uboot-fast/jump/trial.py", boot, payload, here, "--sample", "--minutes", "0.4", "--initrd",
                       out / f"{how or 'plain'}-{every}.cpio.gz", "--check", CHECK, *kernel]
            done = subprocess.run(command, stdout=subprocess.PIPE, text=True, errors="replace")
            head, _, lab = done.stdout.partition("LAB\n")
            print(f"{here.name}:", " ".join(head.split("\n")).strip(), "|", " ".join(l for l in lab.split("\n") if l.startswith("trial") or "lab: " in l), flush=True)
            if done.returncode:
                (out / f"{here.name}.failed.txt").write_text(done.stdout)
                stop(f"{here} failed")
            if f"lab: laid {len(OVER)} of {len(OVER)}" not in lab:
                (here / "lab-bad.txt").write_text(lab)
                stop(f"{here}: not every file was laid over the build's")
            (here / "lab.txt").write_text(lab)
            print("  " + "\n  ".join(verdict(arm, here)), flush=True)
    report(out)


def times(folder):
    """ms of Linux's clock. bird-ready's are whole ms, the kernel log's exact, "application_ready" in steps of 10."""
    got = {k: v for k, v in json.loads((folder / "sample.json").read_text())["metrics"].items() if k in ("usable", "black_usable", "storage_ready", "application_ready")}
    log, lab = ((folder / name).read_text(errors="replace") for name in ("trial.txt", "lab.txt"))
    lab, _, menu = lab.partition("\nMENU\n")
    menu, _, content = menu.partition("\nCONTENT\n")
    for name, text in (("BIRD open", "bird-init step=mount_flash"), ("BIRD-DATA and SYSTEM open", "bird-init step=mount_sysroot"),
                       ("release check begins", "bird-init release=inventory"), ("release check over", "bird-init release=wait_images"),
                       ("hand-over begins", r"bird-handoff mark=before-handoff"), ("hand-over ends", r"bird-handoff mark=switch-root"), ("storage image attached", r"loop\d: detected capacity change"), ("/storage open", r"EXT4-fs \(loop\d\): mounted"), ("SYSTEM takes over", r"lab: laid")):
        found = re.findall(r"^\[ *(\d+\.\d+)\][^\n]*" + text, log, re.M)
        if found:
            # The storage image is the last loop device before it is mounted.
            got[name] = float(found[-1 if name == "storage image attached" else 0]) * 1000
    if {"storage image attached", "/storage open"} <= got.keys():
        got["  the storage image's mount took"] = got["/storage open"] - got["storage image attached"]
    for name, at in re.findall(r"^bird-ready (\w+) (\d+\.\d+)$", lab, re.M):
        got.setdefault(f"bird-ready {name}", float(at) * 1000)
    # bird-init counts ms from its first instruction, and says when that was.
    first = re.search(r"boot-mark main-entry uptime_us=(\d+)", log)
    for name, title in SERVICES.items():
        for what in ("start pid", "exit code 0"):
            found = re.search(rf"^(\d+\.\d+) {name} {what}", log, re.M)
            if first and found:
                got[f"{title} {'begins' if what[0] == 's' else 'done'}"] = float(found[1]) * 1000 + int(first[1]) / 1000
    if found := re.search(r"^launch_request .*?boot_ms=(\d+)", menu, re.M):
        got["game asked for"] = float(found[1])
    for name, key in (("starter begins", "session-start"), ("emulator begins", "provider-start")):
        if found := re.search(rf"stage={key} uptime=(\d+\.\d+)", content):
            got[name] = float(found[1]) * 1000
    seen = {name: float(at) for name, at in re.findall(r"^game\.txt (retroarch|ppsspp|PPSSPPSDL|bird-kiosk) ([\d.]+)$", lab, re.M)}
    if seen:
        start = max(seen.values())
        pictures = [float(at) for at, kind in re.findall(r"^game\.txt picture ([\d.]+) \d+ (\w+)$", lab, re.M) if float(at) > start and kind == "drawn"]
        got["emulator runs"] = start
        if pictures:
            got["FIRST PICTURE OF THE GAME"] = pictures[0]
    return got


def verdict(arm, folder):
    lab, (has, how), t = (folder / "lab.txt").read_text(errors="replace"), ARMS[arm], times(folder)
    black, shown, game = "black_usable" in t, "usable" in t, "FIRST PICTURE OF THE GAME" in t
    straight = has and how == "straight"
    if "held" in has:
        said = [("PASS " if black and not game else "FAIL ") + "black, and no game"]
        after = lab.rpartition("\nAFTER\n")[2]
        said.append(("PASS " if "\nmenu there" in "\n" + after else "FAIL ") + "the menu afterward")
        word = re.search(r"^word ([0-9a-f]{8})", lab.rpartition("WORD\n")[2], re.M)
        said.append(("PASS " if word and word[1] == "00000000" else "FAIL ") + f"the word afterward: {word[1] if word else 'not read'}")
        return said + ["LOOK " + l for l in re.findall(r"^(?:owner|log|written) .*$", after, re.M)]
    said = [("PASS " if (black and not shown and game if straight else shown and not black and (game or not how)) else "FAIL ")
            + ("black, never the menu, then the game" if straight else "the menu" + (", then the game" if how else ""))]
    word = re.search(r"^word ([0-9a-f]{8})", lab.rpartition("WORD\n")[2], re.M)
    if straight:
        said.append(("PASS " if word and word[1] == "00000000" else "FAIL ") + f"the word afterward: {word[1] if word else 'not read'}")
    if how:
        after, _, _ = lab.rpartition("\nAFTER\n")[2].partition("\nWORD\n")
        now, up = re.search(r"^now (\d+)\n(\d+)$", after, re.M).groups()
        lines = [l.split(" ") for l in re.findall(r"^log ([ge] .*)$", after, re.M)]
        ours = [l for l in lines if int(l[3]) >= int(now) - int(up) - 1]    # the start's own, by the clock
        kept, back = re.findall(r"^written (.*)$", after, re.M), "\nmenu there" in "\n" + after
        said.append(("PASS " if back else "FAIL ") + "the menu afterward")
        said.append(("PASS " if kept else "LOOK ") + f"files the game wrote on its way out: {len(kept)}")
        if lines:
            said.append(("PASS " if [l[0] for l in ours] == ["g", "e"] else "FAIL ") + f"the play log: {' '.join(l[0] for l in ours) or 'nothing'}")
        owner = re.search(r"^owner (.*)$", after, re.M)
        # A press this early may come before or after the moment at which PID 1 looks.
        if straight or owner:
            said.append(("PASS " if owner and has and owner[1].split()[-1] in ("0", "76" if arm.startswith("psp") else "0") and len(owner[1].split()) == 4 else "FAIL ") + f"started beside the shell: {owner[1] if owner else 'no'}")
    if "/run/bird/card-refuses" in lab:
        said.append("FAIL the start says that the card refuses writes")
    # A card that was not switched off cleanly says so once, that is no fault of ours.
    bad = [l for l in re.findall(r"^\[.*(?:exfat|ext4|I/O error|Unknown symbol|disagrees|section size).*$", lab, re.M | re.I) if re.search("error|Unknown|disagrees|section size|corrupt", l, re.I)]
    return said + ["LOOK " + l for l in bad]


def report(out):
    middle = {}
    for arm, (has, how) in ARMS.items():
        folders = [p.parent for p in sorted(out.glob(f"[0-9]*-{arm}/lab.txt")) if p.parent.name[3:] == arm]
        if not folders:
            continue
        old = arm.removesuffix(arm.rpartition("-")[2]) + "now"
        starts, base = [times(f) for f in folders], middle.get(old, {}) if has else {}
        middle[arm] = {name: statistics.median(v) for name in dict.fromkeys(k for s in starts for k in s) if (v := [s[name] for s in starts if name in s])}
        print(f"\n{arm}: {len(starts)} starts, medians in ms of Linux's clock (lowest to highest)" + (f", and against {old}" if base else ""))
        for name, value in sorted(middle[arm].items(), key=lambda x: x[1] if x[0][0] != " " else middle[arm]["/storage open"] + .01):
            values = [s[name] for s in starts if name in s]
            print(f"  {name:34} {value:8.1f} ({min(values):.1f} to {max(values):.1f}) n={len(values)}" + (f"  {value - base[name]:+.1f}" if name in base else ""))
        failed = [f"{f.name}: {line}" for f in folders for line in verdict(arm, f) if not line.startswith("PASS")]
        print("  all passed" if not failed else "  " + "\n  ".join(failed))
    print()
    for arm, seen in middle.items():
        if "FIRST PICTURE OF THE GAME" in seen:
            begins = f", its starter began at {seen['starter begins']:.0f}" if "starter begins" in seen else ""
            print(f"{arm:20} the game's first picture at {seen['FIRST PICTURE OF THE GAME']:.0f}{begins}")


def main():
    words, rounds = sys.argv[1:], 0
    if "--rounds" in words:
        at = words.index("--rounds")
        rounds = int(words[at + 1])
        del words[at:at + 2]
    what, paths = words[0] if words else "", [Path(w).resolve() for w in words[1:]]
    if what == "take" and len(paths) == 2:
        take(*paths)
    elif what == "make" and len(paths) == 3:
        make(*paths)
    elif what == "run" and len(paths) > 4:
        run(*paths[:4], words[5:], rounds)
    elif what == "game-on" and len(paths) == 3:
        game_on(*paths[:2], words[3])
    elif what == "game-off" and len(paths) == 2:
        sys.exit(game_off(*paths))
    elif what == "compare" and len(paths) == 2:
        sys.exit(compare(*paths))
    elif what == "report" and len(paths) == 1:
        report(*paths)
    else:
        raise SystemExit(__doc__)


main()
