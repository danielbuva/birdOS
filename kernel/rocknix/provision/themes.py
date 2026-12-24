#!/usr/bin/env python3
"""Start with an added theme's menu, or with ours again (docs/FRONTENDS.md), or
with a picture of one's own behind our menu (docs/START_PICTURE.md).

themes.py ID       Manage > Appearance > Themes: ask, then change the start
themes.py picture  Manage > Appearance > Start picture
themes.py renew    after the chosen theme was updated or removed
themes.py failed   the menu stopped: leave a theme of one's own, 0 when it did

A theme is an app package (docs/APPS.md) with the line "menu 1". Its folder
early/ holds the menu for the start: the program `menu` and its files, listed in
early.tsv. That list is signed with a key of the build itself, because the apps
key must not be able to change what a start runs. This makes a second start
archive from the build's own one: every part of it except our menu, then the
theme's files, and those only at /opt/bird/bird-launcher and in /opt/bird/theme.
The selector then names that archive. No theme brings an /init, a check, a key
or a tool of the start.

Two more things may be in /opt/bird/theme. One is start.bird, a theme the person
converted (docs/ES_THEMES.md). It is data and has no signature: the signed program
that reads it draws all of it once, as nobody, before it is taken. The other is
`choice`, a look's few digits from the card, for its first picture.

Our archive and the build's folder are never written. Exit 10 asks for a restart.
"""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import zlib

import offline as u

# What a menu may expect of this build. A theme is a whole launcher, so beside the
# start's contract (the number in app.tsv's menu line) it has to be made from the
# same menu tree: its rows and their actions. generate-launcher-menu.py keeps
# MENU_TREE; a theme from another tree gets our menu and the reason.
MENU_TREE = "e3fb4518"


def contract(menu):
    return f"{menu}.{MENU_TREE}"


CONTRACTS = (contract("1"),)
ARCHIVE = "bird-initramfs.cpio.gz"
MENU = "opt/bird/bird-launcher"
FILES = "opt/bird/theme"
OURS = {MENU, "opt/bird/launcher-base.xrgb"}  # Only our menu reads these.
UNPACKED_LIMIT = 8 << 20
GROWTH_LIMIT = 2 << 20  # Packed, over our own archive: about 88 ms more start.
FILE = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,63}")
SCOPE = "/usr/bin/bird-scope"
# A start picture is kept in the same folder and named as a theme of this name
# would be, so the updater and the cleaning up treat it like one.
PICTURE = "start-picture"
STATE = "Bird/state"
STAGED = f"{STATE}/{PICTURE}-new.rgb"  # What the Photos app leaves: the screen as RGB.
WALL = "opt/bird/launcher-base.xrgb"
# A theme the person converted themselves, for the package that draws such files.
OWN, OWN_APP = "own-theme", "plumage"
OWN_FILE = f"Bird/app-files/{OWN_APP}/start.bird"
OWN_LIMIT = 512 << 10
TRY_SECONDS = 8  # The program stops itself after five.
REFUSED = {1: "it is not a converted theme", 2: "it draws too much at once"}
CHOICE = re.compile(rb"[0-9]{1,8}\n")
SCREEN = (720, 480)
# The parts of the screen our menu doesn't paint over, as launcher_theme.py
# derives them from themes/bird-default. The test compares.
REGIONS = ((0, 0, 720, 36), (0, 36, 160, 40), (560, 36, 160, 40), (0, 76, 720, 28),
           (0, 104, 160, 288), (560, 104, 160, 288), (0, 392, 163, 3), (560, 392, 160, 3), (0, 395, 720, 85))
BASE_BYTES = sum((w + (w & 1))*4*h for _, _, w, h in REGIONS)
FOOTER = (160, 404, 400, 60)  # The help line stands here, so a photo is darkened under it.
# Colour levels and the size of a pixel block, finest first. A picture is made
# plainer until the start file is no larger than ours.
PLAINER = ((256, 1), (64, 1), (32, 1), (32, 2), (16, 2), (16, 4), (8, 4))


# ---- the start archive ----
def pieces(data):
    """(bytes as stored, unpacked) of each gzip file in a row. Linux unpacks them
    one after the other and skips zeros between them."""
    at, found = 0, []
    while at < len(data):
        if not data[at]:
            at += 1
            continue
        u.require(data[at:at+2] == b"\x1f\x8b", "this version's start can not hold a theme")
        unpack = zlib.decompressobj(31)
        body = unpack.decompress(data[at:], 64 << 20)
        u.require(unpack.eof, "damaged start archive")
        end = len(data) - len(unpack.unused_data)
        found.append((data[at:end], body))
        at = end
    return found


def entries(body):
    """(path, whole entry) of a newc cpio, without its end mark."""
    at = 0
    while True:
        head = body[at:at+110]
        u.require(len(head) == 110 and head[:6] == b"070701", "damaged start archive")
        size, name_size = int(head[54:62], 16), int(head[94:102], 16)
        name = body[at+110:at+109+name_size].decode()
        data = at + (110 + name_size + 3 & ~3)
        end = data + (size + 3 & ~3)
        u.require(end <= len(body), "damaged start archive")
        if name == "TRAILER!!!":
            return
        yield name.removeprefix("./"), body[at:end]
        at = end


def entry(name, mode, data=b"", number=0):
    head = b"070701" + b"".join(b"%08X" % n for n in (
        number, mode, 0, 0, 1, 1767225600, len(data), 0, 0, 0, 0, len(name)+1, 0))
    out = head + name.encode() + b"\0"
    out += bytes(-len(out) % 4) + data
    return out + bytes(-len(out) % 4)


def packed(parts):
    body = b"".join(parts) + entry("TRAILER!!!", 0)
    return gzip.compress(body + bytes(-len(body) % 512), 9, mtime=0)


def with_theme(archive, files, growth=GROWTH_LIMIT):
    """The signed archive with files (name: bytes) of a theme for our menu's."""
    out, had = [], set()
    for stored, body in pieces(archive):
        listed = list(entries(body))
        ours = OURS & {name for name, _ in listed}
        u.require(not any(name == FILES or name.startswith(FILES+"/") for name, _ in listed)
                  and not ours & had, "damaged start archive")
        had |= ours
        out.append(packed(whole for name, whole in listed if name not in OURS) if ours else stored)
    u.require(MENU in had, "this version's start can not hold a theme")
    theme = [entry(FILES, 0o40755, number=1)]
    for number, (name, data) in enumerate(sorted(files.items()), 2):
        where, mode = (MENU, 0o100755) if name == "menu" else (f"{FILES}/{name}", 0o100644)
        theme.append(entry(where, mode, data, number))
    out.append(packed(theme))
    joined = b"".join(part + bytes(-len(part) % 512) for part in out[:-1]) + out[-1]
    u.require(len(joined) <= len(archive) + growth, "the theme is too big")
    return joined


# ---- a look's own sounds (tools/system/bird-look-sounds.h) ----
SOUNDS = ("move", "open", "back", "value", "error", "extra1", "extra2", "extra3", "extra4")
SOUND_FILE = "menu-sounds"
SOUND_SAMPLES, SOUND_PEAK, RATE = 65536, 8192, 48000


def samples(wav, longest):
    """The samples of a WAV that is 48 kHz, 16-bit, mono PCM and not too long."""
    u.require(wav[:4] == b"RIFF" and wav[8:12] == b"WAVE", "not a WAV file")
    at, form = 12, None
    while at + 8 <= len(wav):
        kind, size = wav[at:at+4], int.from_bytes(wav[at+4:at+8], "little")
        body = wav[at+8:at+8+size]
        u.require(len(body) == size, "the WAV file is cut short")
        if kind == b"fmt ":
            u.require(size >= 16, "not a WAV file")
            form = struct.unpack("<HHIIHH", body[:16])
        elif kind == b"data":
            u.require(form and form[:3] == (1, 1, RATE) and form[5] == 16, "not 48 kHz 16-bit mono PCM")
            u.require(size and not size % 2 and size//2 <= longest, "too long")
            return body
        at += 8 + size + (size & 1)
    raise ValueError("the WAV file has no samples")


def sound_longest(name):
    return RATE * (150 if name == "move" else 400) // 1000


def sound_bank(folder, theme):
    """The players' file for what `folder`/sounds holds, or None. Every problem
    is raised: a package is refused when packed, and ours play on a handheld."""
    held = folder/"sounds"
    if not held.is_dir():
        return None
    u.require(all(p.suffix == ".wav" and p.stem in SOUNDS for p in held.iterdir()), "odd file in sounds/")
    counts, out = [], []
    for name in SOUNDS:
        path = held/f"{name}.wav"
        body = b""
        if path.exists():
            u.require(u.regular(path).stat().st_size <= 64 << 10, f"sounds/{name}.wav: too long")
            body = samples(path.read_bytes(), sound_longest(name))
        values = struct.unpack(f"<{len(body)//2}h", body)
        peak = max(map(abs, values), default=0)
        if peak > SOUND_PEAK:  # all of one sound by the same amount
            body = struct.pack(f"<{len(values)}h", *(v*SOUND_PEAK//peak for v in values))
        counts.append(len(values))
        out.append(body)
    u.require(sum(counts) <= SOUND_SAMPLES, "the sounds are over 128 KB together")
    u.require(len(theme.encode()) < 24, "the theme's name is too long")
    if not sum(counts):
        return None
    return struct.pack("<8s24s9I", b"BSOUNDS1", theme.encode(), *counts) + b"".join(out)


def keep_sounds(data, work, folder=None, theme=None):
    """The chosen look's sounds, or none. Never a reason to refuse the look."""
    target = data/STATE/SOUND_FILE
    try:
        content = folder and sound_bank(folder, theme)
    except (OSError, ValueError, struct.error) as error:
        print(f"bird theme: its sounds are left out: {error}", flush=True)
        content = None
    try:
        if content:
            write(content, target, target.parent/u.SCRATCH, work)
        elif target.exists():
            u.erase([target])
    except (OSError, ValueError) as error:
        print(f"bird theme: its sounds: {error}", flush=True)


# ---- a picture behind our menu ----
def plainer(rgb, levels, block):
    """The picture with fewer colours and, past that, square blocks of pixels."""
    width, height = SCREEN
    step = 256 // levels
    out = rgb.translate(bytes((v // step)*255 // (levels-1) for v in range(256)))
    if block > 1:
        rows = []
        for y in range(0, height, block):
            row = out[y*width*3:(y+1)*width*3]
            wide = bytearray(width*3)
            for c in range(3):
                for n in range(block):
                    wide[n*3+c::block*3] = row[c::block*3]
            rows.append(bytes(wide)*block)
        out = b"".join(rows)
    return out


def wallpaper(rgb):
    """The file our menu reads: the visible parts of the screen, B G R and a
    spare byte, each row an even number of pixels."""
    width, height = SCREEN
    u.require(len(rgb) == width*height*3, "the picture is damaged")
    xrgb = bytearray(width*height*4)
    xrgb[0::4], xrgb[1::4], xrgb[2::4] = rgb[2::3], rgb[1::3], rgb[0::3]
    x, y, w, h = FOOTER
    half = bytes(v >> 1 for v in range(256))
    for row in range(y, y+h):
        at = (row*width + x)*4
        xrgb[at:at+w*4] = xrgb[at:at+w*4].translate(half)
    out = bytearray()
    for x, y, w, h in REGIONS:
        for row in range(y, y+h):
            at = (row*width + x)*4
            out += xrgb[at:at+w*4] + bytes((w & 1)*4)
    return bytes(out)


def with_picture(archive, base):
    """The signed archive with another wallpaper, everything else as it was."""
    u.require(len(base) == BASE_BYTES, "the picture is damaged")
    out, found = [], 0
    for stored, body in pieces(archive):
        listed = list(entries(body))
        here = sum(name == WALL for name, _ in listed)
        found += here
        out.append(packed(entry(WALL, 0o100644, base, int(whole[6:14], 16)) if name == WALL else whole
                          for name, whole in listed) if here else stored)
    u.require(found == 1, "this version's start can not hold a picture")
    return b"".join(part + bytes(-len(part) % 512) for part in out[:-1]) + out[-1]


def fits(archive, content):
    """No larger than ours, as a whole and piece by piece: a start may one day
    read the pieces apart, and the one with the picture must not grow either."""
    return len(content) <= len(archive) and all(
        len(new) <= len(old) for (old, _), (new, _) in zip(pieces(archive), pieces(content)))


def fitted(archive, rgb):
    """(wallpaper, start archive) for a picture, never larger than ours, so a
    start takes no longer than with our own."""
    for levels, block in PLAINER:
        base = wallpaper(plainer(rgb, levels, block))
        content = with_picture(archive, base)
        if fits(archive, content):
            return base, content
    raise ValueError("this picture has too much detail")


def number_of(base):
    return str(int(hashlib.sha256(base).hexdigest()[:7], 16) + 1)


def kept(data, number):
    return data/STATE/f"{PICTURE}-{number}.xrgb"


def pictures(data):
    """The kept wallpapers, newest first."""
    found = (data/STATE).glob(PICTURE+"-[1-9]*.xrgb")
    return sorted(found, key=lambda p: p.stat().st_mtime_ns, reverse=True)


def forget(data, keep=None):
    u.erase([p for p in pictures(data) if p != keep])


def keep_picture(data, base, work):
    target = kept(data, number_of(base))
    write(base, target, target.parent/u.SCRATCH, work)
    os.utime(target)
    return number_of(base)


# ---- packages ----
def listing(theme, number, files, contract=CONTRACTS[0]):
    """early.tsv: what the build's key signs."""
    lines = [("bird-theme", contract), ("id", theme), ("number", number),
             *(("file", name, len(body), hashlib.sha256(body).hexdigest()) for name, body in sorted(files.items()))]
    return "".join("\t".join(map(str, line)) + "\n" for line in lines).encode()


def early(folder, theme, number, keys):
    """What the theme puts into the start: exactly the files its signed list names."""
    text, signature = ((u.regular(folder/name)).read_bytes() for name in ("early.tsv", "early.sig"))
    u.require(len(text) <= 16 << 10 and len(signature) <= 512, "the theme is damaged")
    u.check_signature(text, signature, keys)
    first, *lines = [line.split("\t") for line in text.decode("ascii").splitlines()]
    u.require(first[0] == "bird-theme" and first[1] in CONTRACTS, "it needs another version of birdos")
    files, total = {}, 0
    for line in lines[2:]:
        u.require(len(line) == 4 and line[0] == "file" and FILE.fullmatch(line[1]), "the theme is damaged")
        path = u.regular(folder/"early"/line[1])
        total += path.stat().st_size
        u.require(total <= UNPACKED_LIMIT, "the theme is too big")
        files[line[1]] = path.read_bytes()
    # The same text again from what was read: every size, digest, the id and the number.
    u.require(listing(theme, number, files, first[1]) == text and files.get("menu", b"")[:4] == b"\x7fELF",
              "the theme is damaged")
    return files


def installed(data, theme):
    """The number of an installed app, or None. A picture's is of what it holds,
    and so is that of a theme of one's own."""
    if theme == PICTURE:
        found = pictures(data)
        return found[0].stem.rsplit("-", 1)[1] if found else None
    if theme == OWN:
        try:
            return own_number(data, own(data))
        except (OSError, ValueError):
            return None
    try:
        lines = (data/"Bird/apps/installed.tsv").read_text().splitlines()
    except FileNotFoundError:
        return None
    numbers = [f[2] for f in (line.split("\t") for line in lines) if f[:2] == ["app", theme] and len(f) == 6]
    return numbers[0] if len(numbers) == 1 and re.fullmatch("[1-9][0-9]{0,8}", numbers[0]) else None


def mounted(theme):
    """The folder of an installed package, mounted by whoever mounts all of them."""
    out = subprocess.run([SCOPE, "menu", theme], stdout=subprocess.PIPE, check=True, text=True).stdout.strip()
    return next(p for p in Path(out).parents if (p/"app.tsv").is_file())


# ---- what the person puts into a theme's start ----
def own(data):
    """The start file the person's converter wrote."""
    path = u.regular(data/OWN_FILE)
    u.require(64 <= path.stat().st_size <= OWN_LIMIT, REFUSED[1])
    return path.read_bytes()


def own_number(data, body):
    """Of the file and of the program that draws it: another of either is new."""
    app = installed(data, OWN_APP)
    return number_of(app.encode() + b"\n" + body) if app else None


def try_own(program, body, work):
    """Let the signed program draw all of it in memory. Whatever a bad file does
    to it happens here and not in a start."""
    work.mkdir(parents=True, exist_ok=True)
    copy = work/"own-theme"
    copy.write_bytes(body)
    try:
        code = subprocess.run([program, "--try", copy], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              env={}, timeout=TRY_SECONDS).returncode
    except subprocess.TimeoutExpired:
        code = -1
    finally:
        copy.unlink()
    u.require(not code, REFUSED.get(code, "it would stop the menu" if code < 0 else "it can not be tried"))


def choice(data, theme):
    """The digits a look keeps on the card for its first picture, or None."""
    path = data/STATE/f"theme-choice-{theme}"
    try:
        body = path.read_bytes() if u.regular(path).stat().st_size <= 9 else b""
    except (OSError, ValueError):
        return None
    return body if CHOICE.fullmatch(body) else None


def built_choice(flash):
    """The digits in the archive the selector names, or None."""
    release, (theme, number) = u.selected(flash/u.SELECTOR), chosen(flash)
    archive = u.regular(flash/u.THEMES/release/f"{theme}-{number}.cpio.gz").read_bytes()
    for name, whole in entries(pieces(archive)[-1][1]):
        if name == f"{FILES}/choice":
            size = int(whole[54:62], 16)
            return whole[-(size + 3 & ~3):][:size]
    return None


def outdated(flash, data):
    """The start still shows an older file or older digits than the card has."""
    theme, number = chosen(flash)
    if theme == OWN:
        return installed(data, OWN) not in (None, number)
    try:
        return choice(data, theme) not in (None, built_choice(flash))
    except (OSError, ValueError, zlib.error):  # Damaged: its row must still lead back to ours.
        return False


# ---- the choice ----
def chosen(flash):
    """(id, number) of the theme the next start shows, or None for our menu."""
    theme = u.plain_selector(flash/u.SELECTOR)[1]
    return tuple(theme.rsplit("-", 1)) if theme else None


def signed(flash, data, release):
    """The build's description, once the selector and the archive agree with it.
    Its other files were checked at the start and are not read here."""
    boot = flash/"bird-releases"/u.release_id(release)
    desc = u.read_description(*u.described(data, release), boot/"update/trust.pubs")
    u.require(desc["release"] == release and u.selected(flash/u.SELECTOR) == release, "restart first")
    u.require(u.record(boot/u.SELECTOR) == desc["boot"][u.SELECTOR]
              and u.plain_selector(flash/u.SELECTOR)[0] == (boot/u.SELECTOR).read_bytes(), "damaged selector")
    u.require(u.record(boot/ARCHIVE) == desc["boot"][ARCHIVE], "damaged start archive")
    return boot, desc


def write(content, target, scratch, work):
    work.mkdir(parents=True, exist_ok=True)
    source = work/"theme-file"
    source.write_bytes(content)
    try:
        u.publish(source, target, [len(content), hashlib.sha256(content).hexdigest()], scratch)
    finally:
        source.unlink()


def use(flash, data, release, theme, work, *, folder=mounted):
    """Start this build with an installed theme from now on. The archive is whole
    on the card before the selector names it, so a cut leaves the old choice."""
    boot, desc = signed(flash, data, release)
    app, package, body = theme, None, None
    if theme == OWN:
        app, body = OWN_APP, own(data)
    number = own_number(data, body) if body else installed(data, theme)
    u.require(number, "the theme is not installed")
    if theme == PICTURE:
        base = u.regular(kept(data, number)).read_bytes()
        u.require(number_of(base) == number, "the picture is damaged")
        content = with_picture((boot/ARCHIVE).read_bytes(), base)
        u.require(fits((boot/ARCHIVE).read_bytes(), content), "this picture has too much detail")
    else:
        package = folder(app)
        files = early(package, app, installed(data, app), boot/"update/trust.pubs")
        if digits := choice(data, app):
            files["choice"] = digits
        if body:
            try_own(package/"bin/menu", body, work)
            files["start.bird"] = body
        content = with_theme((boot/ARCHIVE).read_bytes(), files, 0 if body else GROWTH_LIMIT)
    name = f"{theme}-{number}"
    target = flash/u.THEMES/release/f"{name}.cpio.gz"
    u.check_selector_scratch(flash)
    u.ready(flash)
    # The next build must still fit beside this one. Its room is taken already
    # while two are on the card.
    later = 0 if len(u.stored_builds(data)) > 1 else sum(size for size, _ in desc["boot"].values())
    u.require(u.shutil.disk_usage(flash).free >= len(content) + later + u.MARGIN, "no room on the boot drive")
    # From here to the new selector nothing may tidy: it names no archive yet.
    write(content, target, flash/"bird-releases"/u.SCRATCH, work)
    plain = (boot/u.SELECTOR).read_bytes()
    ours = f"/bird-releases/{release}/{ARCHIVE}".encode()
    u.require(plain.count(ours) == 1, "damaged selector")
    write(plain.replace(ours, f"/{u.THEMES}/{release}/{name}.cpio.gz".encode()),
          flash/u.SELECTOR, flash/"extlinux"/u.SCRATCH, work)
    u.require(chosen(flash) == (theme, number) and u.selected(flash/u.SELECTOR) == release, "the choice failed")
    u.tidy(flash)
    keep_sounds(data, work, package, app)


def leave(flash, data, release, work):
    """Our menu again: the selector as the build signed it, then the archive goes."""
    boot, desc = signed(flash, data, release)
    u.check_selector_scratch(flash)
    u.ready(flash)
    write((boot/u.SELECTOR).read_bytes(), flash/u.SELECTOR, flash/"extlinux"/u.SCRATCH, work)
    u.require(u.record(flash/u.SELECTOR) == desc["boot"][u.SELECTOR], "the choice failed")
    u.tidy(flash)
    keep_sounds(data, work)


def renew(flash, data, release, work, theme=None, *, folder=mounted):
    """Make the start fit the theme's installed number and this build. A theme
    that is gone, or does not work here, gives our menu and the reason."""
    now = chosen(flash)
    theme = theme or now and now[0]
    if not theme or now and now == (theme, installed(data, theme)):
        return None
    try:
        use(flash, data, release, theme, work, folder=folder)
        return None
    except (OSError, ValueError, KeyError, UnicodeError, StopIteration, subprocess.SubprocessError) as error:
        if chosen(flash):
            leave(flash, data, release, work)
        return str(error)


def choose_picture(card, desc_boot):
    """Show each picture that can be chosen. A takes it, B shows the next."""
    console = card.console
    now = chosen(card.flash)
    signed_archive = (desc_boot/ARCHIVE).read_bytes()
    choices = []
    staged = card.data/STAGED
    if staged.is_file():
        choices.append(("YOUR PHOTO", u.regular(staged).read_bytes()))
    choices.append(("BLACK", bytes(SCREEN[0]*SCREEN[1]*3)))
    if now:
        choices.append(("THE BIRDOS PICTURE", None))
    for name, rgb in choices:
        if rgb is None:
            if not console.ask("START WITH THE BIRDOS PICTURE?", "", "THE HANDHELD RESTARTS", "",
                               "A  USE IT", "B  NEXT"):
                continue
            return lambda: card.change(back_to_ours, card.running, card.work)
        base, content = fitted(signed_archive, rgb)
        if now == (PICTURE, number_of(base)):
            continue
        note = "THE CHOSEN MENU THEME IS LEFT" if now and now[0] != PICTURE else "THE HANDHELD RESTARTS"
        hint = () if staged.is_file() else ("YOUR OWN: OPEN ONE IN PHOTOS, PRESS SELECT",)
        if not console.ask(f"START WITH {name}?", "", note, *hint, "", "A  USE IT", "B  NEXT"):
            continue

        def take(base=base):
            number = keep_picture(card.data, base, card.work)
            card.change(use, card.running, PICTURE, card.work)
            forget(card.data, kept(card.data, number))
        return take
    console.tell("NOTHING CHANGED")
    return None


def back_to_ours(flash, data, release, work):
    leave(flash, data, release, work)
    forget(data)


def run(card, argv):
    from handheld import RESTART, check_files, check_loader
    console, work = card.console, card.work
    name = "THE THEME"
    try:
        if argv == ["renew"]:
            why = card.change(renew, card.running, work)
            print(f"bird theme: renewed: {why or 'fits'}", flush=True)
            return 0
        theme, = argv
        now = chosen(card.flash)
        if theme == "failed":
            if not now or now[0] != OWN:
                return 1
            card.change(leave, card.running, work)
            print("bird theme: the person's own is left", flush=True)
            return 0
        check_files(card.volume, card.data)
        check_loader(card.disk)
        if theme == "picture":
            name = "THE PICTURE"
            act = choose_picture(card, card.flash/"bird-releases"/card.running)
            if not act:
                return 0
            u.require(card.charged(), "charge the battery first")
            console.show("ONE MOMENT", "DO NOT TURN OFF")
            act()
            console.show("RESTARTING")
            return RESTART
        lines = (card.data/"Bird/apps/installed.tsv").read_text().splitlines()
        name = next(f[5] for f in (line.split("\t") for line in lines) if f[:2] == ["app", theme])
        # One package draws the converted theme it brings, or the person's own.
        pick = OWN if theme == OWN_APP and os.path.lexists(card.data/OWN_FILE) else theme
        here = now and now[0] in (theme, OWN if theme == OWN_APP else theme)
        if here and (now[0] == theme != pick or outdated(card.flash, card.data)):
            what = "THE NEW THEME FILE" if pick == OWN else "YOUR CHOICES IN "+name
            if console.ask(f"START WITH {what}?", "", "THE NEXT START SHOWS IT", "", "A  USE IT", "B  NEXT"):
                u.require(card.charged(), "charge the battery first")
                console.show("ONE MOMENT", "DO NOT TURN OFF")
                card.change(use, card.running, pick, work)
                console.tell("THE NEXT START SHOWS IT")
                return 0
        if here:
            if not console.ask("GO BACK TO THE BIRDOS MENU?", "", "THE HANDHELD RESTARTS", "",
                               "A  GO BACK", "B  KEEP "+name):
                return 0
            u.require(card.charged(), "charge the battery first")
            console.show("ONE MOMENT", "DO NOT TURN OFF")
            card.change(leave, card.running, work)
        else:
            if not console.ask(f"USE {name}?", "", "THE HANDHELD RESTARTS", "", "A  USE IT", "B  CANCEL"):
                return 0
            u.require(card.charged(), "charge the battery first")
            console.show("ONE MOMENT", "DO NOT TURN OFF")
            card.change(use, card.running, pick, work)
        console.show("RESTARTING")
        return RESTART
    except (OSError, ValueError, KeyError, UnicodeError, StopIteration, json.JSONDecodeError,
            subprocess.SubprocessError) as error:
        print(f"bird theme: {error}", flush=True)
        if argv not in (["renew"], ["failed"]):
            console.tell(f"{name} CAN NOT BE USED", str(error))
        return 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    from handheld import Card
    sys.exit(run(Card(), sys.argv[1:]))
