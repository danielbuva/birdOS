#!/usr/bin/env python3
"""Start with an added theme's menu, or with ours again (docs/FRONTENDS.md), or
with a picture of one's own behind our menu (docs/START_PICTURE.md).

themes.py ID       Settings > Appearance > Themes: ask, then put that menu up
themes.py write ID behind that menu: make the next start show it too ("-": ours)
themes.py picture  Settings > Appearance > Menu background
themes.py home     Home changed: the start's first picture follows it
themes.py renew    after the chosen theme was updated or removed
themes.py failed   the menu stopped: leave a theme of one's own, 0 when it did,
                   or take the note of Home out of the start, 3 when it did
themes.py start    at the first power off or restart: the look chosen with the card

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
`choice`, a look's few digits from the card, for its first picture. A third,
`home`, is the person's Home for that first picture (docs/MENU.md): the word
`games` or `systems` where Home is made of those, or else their own tiles as the
card keeps them. With our own menu, that note alone is added after the signed
archive, under the name "home-style".

Our archive and the build's folder are never written. A row that changes the menu
or the picture behind it ends with exit 11: the supervisor shows the choice at
once, from the note in /run/bird/theme-switch (ask_switch), and has `write pick`
done behind the menu once it has drawn.
"""
import gzip
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
from types import SimpleNamespace
import zlib

import offline as u

# What a menu may expect of this build. A theme is a whole launcher, so beside the
# start's contract (the number in app.tsv's menu line) it has to be made from the
# same menu tree: its rows and their actions. generate-launcher-menu.py keeps
# MENU_TREE; a theme from another tree gets our menu and the reason.
MENU_TREE = "e2b47495"


def contract(menu):
    return f"{menu}.{MENU_TREE}"


CONTRACTS = (contract("1"),)
OTHER_VERSION = "it needs another version of the system"
ARCHIVE = "bird-initramfs.cpio.gz"
MENU = "opt/bird/bird-launcher"
FILES = "opt/bird/theme"
OURS = {MENU, "opt/bird/launcher-base.xrgb"}  # Only our menu reads these.
UNPACKED_LIMIT = 8 << 20
GROWTH_LIMIT = u.THEME_GROWTH  # 2 MB packed, over our own archive: about 88 ms more start.
PICTURE_ROOM = 376000  # What a picture may take, packed: what ours took through build 20.
FILE = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,63}")
SCOPE = "/usr/bin/bird-scope"
# A start picture is kept in the same folder and named as a theme of this name
# would be, so the updater and the cleaning up treat it like one.
PICTURE = "start-picture"
STATE = "Bird/state"
# The look the page wrote to start with (docs/CHOICES.md): its id, in a file of
# spaces that card_parts.py reserves. It is applied once, then it is gone.
CHOSEN_LOOK = f"{STATE}/start-look"
# A new card's start may hold, in place of its theme, the program that flies the
# welcome's quail in (launcher/bird-welcome-first.h). It is nobody's choice: the
# menu it hands over to is CHOSEN_LOOK's, and that is written in its place.
WELCOME_START = "welcome"
STAGED = f"{STATE}/{PICTURE}-new.rgb"  # What the Photos app leaves: the screen as RGB.
WALL = "opt/bird/launcher-base.xrgb"
# The note of the person's Home in the start archive. With our own menu it is
# named as a theme would be, so the updater renews it and the cleaning up treats
# it like one. Its number is of what it holds.
HOME, HOME_SETTING, HOME_TILES, HOME_FILE = "home-style", f"{STATE}/home-style", f"{STATE}/home-tiles", "home"
HOME_LIMIT = 4094  # What the menu reads (HOME_TEXT_MAX).
# The roots that lead nowhere, so that the first picture leaves out or grays the
# right ones. The start's menu leaves the line at HOME_SEEN when the note was wrong.
HOME_QUIET, HOME_SEEN = f"{STATE}/home-quiet", Path("/run/bird/home-quiet")
QUIET_LINE = re.compile(rb"(?:[a-z]+(?: [a-z]+)*)?\n")
# A release and, under it, the note its start's menu stopped with.
HOME_REFUSED = f"{STATE}/home-refused"
# The start is still to be rewritten: the tries at a later start, so far. Written
# before each try and erased once it worked, so one that was cut off or killed counts.
HOME_RETRY = f"{STATE}/home-retry"
HOME_TRIES = 3  # Then only a change of Home asks again.
# The tiles our menu has without a file, so a card that holds just these has no
# note: nothing is written for it (test-themes.py keeps this in step).
HOME_USUAL = b"play listen read watch create tools recent manage quit".split()
HOME_WORK = "bird-home"  # Beside the updater's work folder, /run/bird-update.
SWITCH = 11  # The exit that asks the supervisor for another menu now.
LATER = 3  # `write` beside a game: nothing written, to be asked again.
# A theme the person brings themselves, unsigned, for the package that draws such
# files: one they converted, or one made with the theme maker, whose program has a
# package of its own so that converted themes pay nothing for it. After a start
# whose menu stopped, `themes.py failed` leaves either of them for good.
OWN, OWN_APP = "own-theme", "plumage"
MADE, MADE_APP = "own-theme-made", "wren"
OWNERS = {OWN: OWN_APP, MADE: MADE_APP}
OWN_FILE = f"Bird/app-files/{OWN_APP}/start.bird"
MADE_FILE = f"Bird/app-files/{MADE_APP}/start.bird"
FILES_OF = {OWN: OWN_FILE, MADE: MADE_FILE}
OWN_LIMIT = 512 << 10
TRY_SECONDS = 8  # The program stops itself after five.
REFUSED = {1: "it is not a converted theme", 2: "it draws too much at once"}
CHOICE = re.compile(rb"[0-9]{1,8}\n")
SCREEN = (720, 480)
# The menu's own flat colour (apps and the other screens stand on it already),
# offered as a background. It is left flat: no darker strip for the help line.
FLAT = (10, 14, 20)
# The parts of the screen our menu doesn't paint over, as launcher_theme.py
# derives them from themes/bird-default. The test compares.
REGIONS = ((0, 0, 720, 36), (0, 36, 160, 40), (560, 36, 160, 40), (0, 76, 720, 28),
           (0, 104, 160, 288), (560, 104, 160, 288), (0, 392, 163, 3), (560, 392, 160, 3), (0, 395, 720, 85))
BASE_BYTES = sum((w + (w & 1))*4*h for _, _, w, h in REGIONS)
FOOTER = (160, 404, 400, 76)  # The help line stands here, so a photo is darkened under it.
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


def start_archive(path):
    """The start archive in this file, without the kernel's late part."""
    return u.apart(u.regular(path).read_bytes())[0]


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


def with_home(archive, note):
    """The archive, and after it the note of the person's Home."""
    part = packed([entry(FILES, 0o40755, number=1), entry(f"{FILES}/{HOME_FILE}", 0o100644, note, 2)])
    return archive + bytes(-len(archive) % 512) + part


# ---- a look's own sounds (tools/system/bird-look-sounds.h) ----
SOUNDS = ("move", "open", "back", "value", "error", "extra1", "extra2", "extra3", "extra4")
SOUND_FILE = "menu-sounds"
SOUND_SAMPLES, SOUND_PEAK, RATE = 65536, 8192, 48000
TUNE_FILE = "music.tune"
# struct look_tune (tools/system/bird-look-tune.h): 12 bytes, three parts and the taps.
TUNE_STEPS, TUNE_VOICES, TUNE_BYTES = 128, 11, 12 + 4*128


def tune_data(data):
    """A look's tune, as the player takes it, or a refusal."""
    u.require(len(data) == TUNE_BYTES and data[:4] == b"TUN1", "not a tune")
    beats, steps, voices = data[4], data[5], data[6:9]
    u.require(40 <= beats <= 220 and 8 <= steps <= TUNE_STEPS, "a tune too fast, slow, short or long")
    u.require(all(v < TUNE_VOICES for v in voices) and not any(data[9:12]), "an instrument we do not have")
    u.require(all(n < 2 or 24 <= n <= 108 for n in data[12:12 + 3*TUNE_STEPS]), "a note out of range")
    u.require(all(t < 4 for t in data[12 + 3*TUNE_STEPS:]), "an odd tap")
    return data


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
    u.require(all(p.name == TUNE_FILE or p.suffix == ".wav" and p.stem in SOUNDS for p in held.iterdir()),
              "odd file in sounds/")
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
    tune = held/TUNE_FILE
    music = b""
    if tune.exists():
        u.require(u.regular(tune).stat().st_size == TUNE_BYTES, f"sounds/{TUNE_FILE}: not a tune")
        music = tune_data(tune.read_bytes())
    if not sum(counts) and not music:
        return None
    return struct.pack("<8s24s9I", b"BSOUNDS1", theme.encode(), *counts) + b"".join(out) + music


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


def look_sounds(data, work, theme, package=None, app=None):
    """The sounds of this theme. A made theme brings them beside its two files
    on the card, and the menu that draws it is Plumage's, and says so."""
    if theme == MADE:
        keep_sounds(data, work, data/f"Bird/app-files/{MADE_APP}", OWN_APP)
    else:
        keep_sounds(data, work, package, app)


# ---- the menu's colours from a picture ----
# The launcher's palette, in the order of struct launcher_palette, with its own
# values. A picture changes the hue and how strong it is. How light each colour
# is stays ours, so text stands out on any picture and for any colour vision.
# Integers only: site/menu-colors.js does the same sums and must give the same
# colours (the test compares). "Light" here is from squared values.
MAGIC = b"BCOLORS1"
# (name, lightness as a grey of this value, how much colour of 256, which hue)
ROLES = (("background", 20, 150, 0), ("panel", 228, 70, 0), ("menu_panel", 30, 150, 0),
         ("menu_shadow", 12, 120, 0), ("selected", 228, 200, 1), ("primary", 228, 40, 0),
         ("muted", 180, 110, 0), ("inert", 112, 90, 0), ("sidebar", 228, 200, 1),
         ("ink", 30, 150, 0), ("charging", None, 0, 0), ("well", 44, 150, 0))
CHARGING = 0x588968  # Green means charging on every picture.
TRAILER = len(MAGIC) + 4*len(ROLES)
BINS = 24  # of the colour circle


def light(rgb):
    return 2126*rgb[0]*rgb[0] + 7152*rgb[1]*rgb[1] + 722*rgb[2]*rgb[2]


def root(n):
    r = math.isqrt(n)
    return r + (n - r*r > r)


def at_light(rgb, target):
    """The colour made darker, or mixed with white, until it is this light."""
    now = light(rgb)
    if now >= target:
        return tuple(root(c*c*target // now) for c in rgb)
    return tuple(root(c*c + (65025 - c*c)*(target - now) // (650250000 - now)) for c in rgb)


def hues(rgb):
    """[(main colour, strength), (second colour, strength)] of a 720x480 picture.
    A colour is at full saturation; strength is 0 to 256. Every 4th pixel of
    every 4th row is enough."""
    width, height = SCREEN
    u.require(len(rgb) == width*height*3, "the picture is damaged")
    bins = [[0]*5 for _ in range(BINS)]  # weight, count, r, g, b
    seen = 0
    for y in range(0, height, 4):
        for at in range(y*width*3, (y+1)*width*3, 12):
            r, g, b = rgb[at], rgb[at+1], rgb[at+2]
            most, least = max(r, g, b), min(r, g, b)
            chroma = most - least
            seen += 1
            if chroma < 24 or most < 40:
                continue
            if most == r:
                hue = ((g - b)*256 + 1536*chroma) // chroma % 1536
            elif most == g:
                hue = ((b - r)*256 + 512*chroma) // chroma
            else:
                hue = ((r - g)*256 + 1024*chroma) // chroma
            found = bins[hue // 64]
            for n, value in enumerate((chroma, 1, r*chroma, g*chroma, b*chroma)):
                found[n] += value
    grey = ((128, 128, 128), 0)
    if sum(b[0] for b in bins) < seen*6:  # Next to no colour in it.
        return [grey, grey]
    score = [bins[i-1][0] + 2*bins[i][0] + bins[(i+1) % BINS][0] for i in range(BINS)]

    def colour(i):
        weight, count, r, g, b = (sum(bins[(i+d) % BINS][n] for d in (-1, 0, 1)) for n in range(5))
        mean = (r // weight, g // weight, b // weight)
        low, high = min(mean), max(mean)
        pure = tuple((c - low)*255 // (high - low) for c in mean) if high > low else (128, 128, 128)
        return pure, min(256, weight // count * 3)

    main = score.index(max(score))
    far = [i for i in range(BINS) if min((i - main) % BINS, (main - i) % BINS) >= 5
           and score[i] >= max(1, score[main] // 5)]
    second = max(far, key=lambda i: (score[i], -i)) if far else main
    return [colour(main), colour(second)]


def menu_colors(rgb):
    """The finished palette, 0x00RRGGBB in ROLES' order."""
    found, out = hues(rgb), []
    for _, grey, saturation, which in ROLES:
        if grey is None:
            out.append(CHARGING)
            continue
        pure, strength = found[which]
        mix = saturation*strength // 256
        r, g, b = at_light(tuple((128*(256 - mix) + c*mix) // 256 for c in pure), light((grey,)*3))
        out.append(r << 16 | g << 8 | b)
    return out


def trailer(colors):
    return MAGIC + struct.pack(f"<{len(ROLES)}I", *colors)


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


def wallpaper(rgb, colors=None, shade=True):
    """The file our menu reads: the visible parts of the screen, B G R and a
    spare byte, each row an even number of pixels. With colours of its own the
    menu's follow, and the strip with the help line is darkened twice as far:
    its quieter text then stands out on a white picture too. Without shade the
    strip is left as it is, for a background that is dark and flat already."""
    width, height = SCREEN
    u.require(len(rgb) == width*height*3, "the picture is damaged")
    xrgb = bytearray(width*height*4)
    xrgb[0::4], xrgb[1::4], xrgb[2::4] = rgb[2::3], rgb[1::3], rgb[0::3]
    x, y, w, h = FOOTER
    half = bytes(v >> (2 if colors else 1) for v in range(256))
    for row in range(y, y+h if shade else y):
        at = (row*width + x)*4
        xrgb[at:at+w*4] = xrgb[at:at+w*4].translate(half)
    out = bytearray()
    for x, y, w, h in REGIONS:
        for row in range(y, y+h):
            at = (row*width + x)*4
            out += xrgb[at:at+w*4] + bytes((w & 1)*4)
    return bytes(out) + (trailer(colors) if colors else b"")


def with_picture(archive, base):
    """The signed archive with another wallpaper, everything else as it was."""
    u.require(len(base) == BASE_BYTES or
              (len(base) == BASE_BYTES + TRAILER and base[BASE_BYTES:][:len(MAGIC)] == MAGIC),
              "the picture is damaged")
    out, found = [], 0
    for stored, body in pieces(archive):
        listed = list(entries(body))
        here = sum(name == WALL for name, _ in listed)
        found += here
        out.append(packed(entry(WALL, 0o100644, base, int(whole[6:14], 16)) if name == WALL else whole
                          for name, whole in listed) if here else stored)
    u.require(found == 1, "this version's start can not hold a picture")
    return b"".join(part + bytes(-len(part) % 512) for part in out[:-1]) + out[-1]


def room(archive):
    """How far a start may grow for something of the person's own. Our picture is
    a simple drawing and packs small; theirs may be as large as PICTURE_ROOM."""
    ours = [whole for _, body in pieces(archive) for name, whole in entries(body) if name == WALL]
    return max(0, PICTURE_ROOM - len(packed(ours))) if ours else 0


def fits(archive, content):
    """Within the room, as a whole and piece by piece: a start may one day read
    the pieces apart, and the one with the picture must keep to it too."""
    more = room(archive)
    return len(content) <= len(archive) + more and all(
        len(new) <= len(old) + (more if any(name == WALL for name, _ in entries(body)) else 0)
        for (old, body), (new, _) in zip(pieces(archive), pieces(content)))


def fitted(archive, rgb, colors=None, shade=True):
    """(wallpaper, start archive) for a picture, with no more than PICTURE_ROOM
    for it, so a start with any photo takes about as long as any other."""
    for levels, block in PLAINER:
        base = wallpaper(plainer(rgb, levels, block), colors, shade)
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
    # "Newest" goes by this time, and the clock may have been ahead before.
    newest = max((p.stat().st_mtime for p in pictures(data) if p != target), default=0)
    when = max(time.time(), newest + 2)
    os.utime(target, (when, when))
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
    u.require(first[0] == "bird-theme" and first[1] in CONTRACTS, OTHER_VERSION)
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


def home_note(data, release=None):
    """What the first picture should know of Home, or None for Home as it came."""
    def read(name):
        try:
            path = u.regular(data/name)
            return path.read_bytes() if path.stat().st_size <= HOME_LIMIT else b""
        except (OSError, ValueError):
            return b""
    word = read(HOME_SETTING).strip()
    note = word+b"\n" if word in (b"games", b"systems") else None
    if not note:
        # A new card holds the file whether or not anyone chose: padded, blank
        # or the usual tiles all mean none of the person's own.
        tiles = read(HOME_TILES).rstrip()
        if tiles and tiles.split() != HOME_USUAL:
            note = tiles+b"\n"
    quiet = read(HOME_QUIET)
    if QUIET_LINE.fullmatch(quiet) and len(note or b"")+len(quiet) < HOME_LIMIT:
        note = (note or b"")+b"-"+quiet
    if not note or release and read(HOME_REFUSED) == f"{release}\n".encode()+note:
        return None
    return note


def take_quiet(data, seen=None):
    """What this start's menu saw that its note did not say. True if the card
    did not know it either: then the note is written as after any change."""
    try:
        line = (seen or HOME_SEEN).read_bytes()
    except OSError:
        return False
    path = data/HOME_QUIET
    if not QUIET_LINE.fullmatch(line) or path.is_file() and path.read_bytes() == line:
        return False
    # The try is noted first: once the card has the line, no start asks again by itself.
    for name, content in ((HOME_RETRY, b"0\n"), (HOME_QUIET, line)):
        temp = path.with_name(u.SCRATCH)  # A half-written one is known as ours (card_map.py).
        with temp.open("wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, data/name)
    return True


def installed(data, theme, release=None):
    """The number of an installed app, or None. A picture's is of what it holds,
    and so is that of a theme of one's own, and of the note of Home."""
    if theme == HOME:
        note = home_note(data, release)
        return note and number_of(note)
    if theme == PICTURE:
        found = pictures(data)
        return found[0].stem.rsplit("-", 1)[1] if found else None
    if theme in OWNERS:
        try:
            return own_number(data, own(data, theme), theme)
        except (OSError, ValueError):
            return None
    try:
        lines = (data/"Bird/apps/installed.tsv").read_text(errors="replace").splitlines()
    except FileNotFoundError:
        return None
    numbers = [f[2] for f in (line.split("\t") for line in lines) if f[:2] == ["app", theme] and len(f) == 6]
    return numbers[0] if len(numbers) == 1 and re.fullmatch("[1-9][0-9]{0,8}", numbers[0]) else None


def mounted(theme):
    """The folder of an installed package, mounted by whoever mounts all of them."""
    out = subprocess.run([SCOPE, "menu", theme], stdout=subprocess.PIPE, check=True, text=True).stdout.strip()
    return next(p for p in Path(out).parents if (p/"app.tsv").is_file())


# ---- what the person puts into a theme's start ----
def own(data, theme=OWN):
    """The start file the person's converter or theme maker wrote."""
    path = u.regular(data/FILES_OF[theme])
    u.require(64 <= path.stat().st_size <= OWN_LIMIT, REFUSED[1])
    return path.read_bytes()


def own_number(data, body, theme=OWN):
    """Of the file and of the program that draws it: another of either is new."""
    app = installed(data, OWNERS[theme])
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
    archive = start_archive(flash/u.THEMES/release/f"{theme}-{number}.cpio.gz")
    for name, whole in entries(pieces(archive)[-1][1]):
        if name == f"{FILES}/choice":
            size = int(whole[54:62], 16)
            return whole[-(size + 3 & ~3):][:size]
    return None


def outdated(flash, data):
    """The start still shows an older file or older digits than the card has."""
    theme, number = chosen(flash)
    if theme in OWNERS:
        return installed(data, theme) not in (None, number)
    try:
        return choice(data, theme) not in (None, built_choice(flash))
    except (OSError, ValueError, zlib.error):  # Damaged: its row must still lead back to ours.
        return False


# ---- the choice ----
def chosen(flash):
    """(id, number) of the theme the next start shows, or None for our menu as
    it was signed. Home's style alone is (HOME, its number)."""
    theme = u.plain_selector(flash/u.SELECTOR)[1]
    now = tuple(theme.rsplit("-", 1)) if theme else None
    return None if now and now[0] == WELCOME_START else now


def welcoming(flash):
    """Does the start still hold a new card's first program?"""
    theme = u.plain_selector(flash/u.SELECTOR)[1]
    return bool(theme) and theme.rsplit("-", 1)[0] == WELCOME_START


def asked_look(data):
    """(id, tries) of CHOSEN_LOOK. The last of its 32 bytes counts the tries at
    replacing the welcome's program. It is written in place: a count in a file of
    its own would be allocated and freed, which a power cut must not find half done."""
    path = data/CHOSEN_LOOK
    if not os.path.lexists(path):
        return "", 0
    text = u.regular(path).read_bytes()[:64].ljust(32)
    words = text[:31].replace(b"\0", b" ").split()
    look = words[0].decode("ascii", "replace") if words else ""
    return look, int(text[31:32]) if text[31:32].isdigit() else 0


def count_try(data, tried):
    """Before the try: one that is cut or killed counts."""
    path = data/CHOSEN_LOOK
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    try:
        size = os.fstat(fd).st_size
        if size < 31:
            os.pwrite(fd, b" "*(31-size), size)
        os.pwrite(fd, str(tried).encode(), 31)
        os.fsync(fd)
    finally:
        os.close(fd)


def finish_welcome(flash, data, release, work, **mounting):
    """Put the card's theme, or our menu, where the first program is. What
    CHOSEN_LOOK says stays until the start holds it: until then that program
    reads it to start the theme from the card. A theme that fails HOME_TRIES
    times is given up for our menu, and stays choosable. If our menu cannot be
    written either, the start stays as it is. The callers check the battery
    first, so waiting for a charge counts for nothing."""
    if not welcoming(flash):
        u.tidy(flash)  # A cut may have left the first program's file behind.
        return
    look, tried = asked_look(data)
    if tried > HOME_TRIES:
        print("bird theme: the welcome's program stays in the start: nothing could replace it", flush=True)
        return
    count_try(data, tried+1)
    if look and tried < HOME_TRIES and installed(data, look):
        use(flash, data, release, look, work, **mounting)
    else:
        leave(flash, data, release, work)
    u.erase([data/CHOSEN_LOOK])


def to_renew(flash, data):
    """What renew() has to bring into the next build's start. A Home of the person's
    own counts even when this build's start never got its note."""
    return chosen(flash) or ((HOME, None) if home_note(data) else None)


def chosen_theme(flash):
    """chosen(), but None with our own menu in any Home style."""
    now = chosen(flash)
    return None if now and now[0] == HOME else now


def built_home(flash):
    """The note of Home in the archive the selector names, or None."""
    now = chosen(flash)
    if not now:
        return None
    release = u.selected(flash/u.SELECTOR)
    archive = start_archive(flash/u.THEMES/release/f"{now[0]}-{now[1]}.cpio.gz")
    for name, whole in entries(pieces(archive)[-1][1]):
        if name == f"{FILES}/{HOME_FILE}":
            size = int(whole[54:62], 16)
            return whole[-(size + 3 & ~3):][:size]
    return None


def signed(flash, data, release):
    """The build's description, once the selector and the archive agree with it.
    Its other files were checked at the start and are not read here."""
    boot = flash/"bird-releases"/u.release_id(release)
    desc = u.read_description(*u.described(data, release), boot/"update/trust.pubs")
    u.require(desc["release"] == release and u.selected(flash/u.SELECTOR) == release and not u.pending(flash),
              "restart first")
    start = u.fits_screen(flash, desc)
    plain = u.plain_selector(flash/u.SELECTOR)[0]
    u.require(u.record(boot/start) == desc["boot"][start]
              and plain == (boot/start).read_bytes(), "damaged selector")
    u.panel_on_card(flash, plain)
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


def name_start(content, flash, work):
    """Both selectors, in the order that a cut can't hurt (offline.switch)."""
    work.mkdir(parents=True, exist_ok=True)
    source = work/"theme-selector"
    source.write_bytes(content)
    try:
        u.switch(flash, source, [len(content), hashlib.sha256(content).hexdigest()])
    finally:
        source.unlink()


def fitting(flash, data, release, theme, work, folder):
    """Everything that decides whether this theme is accepted, except its size in
    the start and the room for it. Nothing on the card is written."""
    boot, desc = signed(flash, data, release)
    app, package, body = theme, None, None
    note = home_note(data, release)
    if theme in OWNERS:
        app, body = OWNERS[theme], own(data, theme)
    number = own_number(data, body, theme) if body else installed(data, theme, release)
    u.require(number, "the theme is not installed")
    files = None
    if theme not in (HOME, PICTURE):
        package = folder(app)
        files = early(package, app, installed(data, app), boot/"update/trust.pubs")
        if digits := choice(data, app):
            files["choice"] = digits
        if body:
            try_own(package/"bin/menu", body, work)
            files["start.bird"] = body
        if note:
            files[HOME_FILE] = note
    return SimpleNamespace(boot=boot, desc=desc, app=app, package=package, body=body,
                           files=files, note=note, number=number)


def use(flash, data, release, theme, work, *, folder=mounted):
    """Start this build with an installed theme from now on. The archive is whole
    on the card before the selector names it, so a cut leaves the old choice."""
    fit = fitting(flash, data, release, theme, work, folder)
    boot, desc, app, package, body, files, note, number = (
        fit.boot, fit.desc, fit.app, fit.package, fit.body, fit.files, fit.note, fit.number)
    signed_archive, late = u.apart((boot/ARCHIVE).read_bytes())
    if theme == HOME:
        app, content = None, with_home(signed_archive, note)
    elif theme == PICTURE:
        base = u.regular(kept(data, number)).read_bytes()
        u.require(number_of(base) == number, "the picture is damaged")
        content = with_picture(signed_archive, base)
        u.require(fits(signed_archive, content), "this picture has too much detail")
        if note:
            content = with_home(content, note)
    else:
        content = with_theme(signed_archive, files, room(signed_archive) if body else GROWTH_LIMIT)
    content = u.together(content, late)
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
    plain = (boot/u.start_file(flash)).read_bytes()
    ours = f"/bird-releases/{release}/{ARCHIVE}".encode()
    u.require(plain.count(ours) == 1, "damaged selector")
    name_start(plain.replace(ours, f"/{u.THEMES}/{release}/{name}.cpio.gz".encode()), flash, work)
    u.require(chosen(flash) == (theme, number) and u.selected(flash/u.SELECTOR) == release, "the choice failed")
    u.tidy(flash)
    look_sounds(data, work, theme, package, app)


def leave(flash, data, release, work):
    """Our menu again: the selector as the build signed it, then the archive
    goes. With a Home of the person's own, our menu with its note."""
    boot, desc = signed(flash, data, release)
    u.check_selector_scratch(flash)
    u.ready(flash)
    start = u.start_file(flash)
    name_start((boot/start).read_bytes(), flash, work)
    u.require(u.record(flash/u.SELECTOR) == desc["boot"][start], "the choice failed")
    u.tidy(flash)
    keep_sounds(data, work)
    if home_note(data, release):
        try:  # Our menu stands whatever happens here.
            use(flash, data, release, HOME, work)
        except (OSError, ValueError) as error:
            print(f"bird theme: the note of Home is left out: {error}", flush=True)


def follow_home(flash, data, release, work):
    """Make the start's note of Home the card's. True when something was written."""
    now, note = chosen(flash), home_note(data, release)
    if built_home(flash) == note:
        return False
    if now and now[0] != HOME:
        use(flash, data, release, now[0], work)
    elif note:
        use(flash, data, release, HOME, work)
    else:
        leave(flash, data, release, work)
    return True


def note_failed(flash, data, release, work):
    """The start's menu stopped, and the start carries a note of Home: go back
    to the build's signed start file, and don't write that note again. False
    when the start carries none."""
    note = built_home(flash)
    if not note:
        return False
    (data/HOME_REFUSED).write_bytes(f"{release}\n".encode()+note)
    now = chosen(flash)
    if now[0] == HOME:
        leave(flash, data, release, work)
    else:
        use(flash, data, release, now[0], work)
    return True


def update_home(card, again=False):
    """`themes.py home`: the menu asks after a change. `home again`: a later
    start, when that could not be done, or one whose first picture had other
    roots than the card. It runs beside the menu and says nothing
    on the screen: a start that keeps the old note only shows the older Home
    until the card is read. Its work folder of its own tells bird-update.py.
    A download may be writing beside it, so the card is only looked at:
    check_files() would take half-written files for a fault and move them."""
    import card_map
    from handheld import check_loader
    retry = card.data/HOME_RETRY
    card.work = card.work.parent/HOME_WORK
    try:
        tried = 0
        if again and take_quiet(card.data):
            again = False
        if again and retry.is_file():
            text = retry.read_bytes().strip()
            tried = int(text)+1 if text.isdigit() else HOME_TRIES  # Damaged: the last.
        if tried < HOME_TRIES:
            with retry.open("wb") as f:
                f.write(f"{tried}\n".encode())
                f.flush()
                os.fsync(f.fileno())
        elif os.path.lexists(retry):
            u.erase([retry])
    except (OSError, ValueError) as error:
        print(f"bird theme: no note of a later try: {error}", flush=True)
    try:
        if not again and os.path.lexists(card.data/HOME_REFUSED):  # A change: a refused note is tried once more.
            u.erase([card.data/HOME_REFUSED])
        card.work.mkdir(parents=True, exist_ok=True)
        if welcoming(card.flash):
            u.require(card.charged(), "the battery is low")
            u.require(not card_map.look(card.volume), "the card needs checking")
            check_loader(card.disk)
            card.change(finish_welcome, card.running, card.work)
        if built_home(card.flash) != home_note(card.data, card.running):
            u.require(card.charged(), "the battery is low")
            u.require(not card_map.look(card.volume), "the card needs checking")
            check_loader(card.disk)
            card.change(follow_home, card.running, card.work)
            u.require(built_home(card.flash) == home_note(card.data, card.running), "the note was left out")
        # A layout's other theme: the start takes it too, so that a cold start
        # draws it from the first frame.
        now = chosen_theme(card.flash)
        if now and now[0] not in OWNERS and outdated(card.flash, card.data):
            u.require(card.charged(), "the battery is low")
            u.require(not card_map.look(card.volume), "the card needs checking")
            check_loader(card.disk)
            card.change(use, card.running, now[0], card.work)
            u.require(not outdated(card.flash, card.data), "the theme was left out")
        if os.path.lexists(retry):
            u.erase([retry])
    except (OSError, ValueError, KeyError, UnicodeError, StopIteration, zlib.error,
            subprocess.SubprocessError) as error:
        print(f"bird theme: Home is not in the start yet: {error}", flush=True)
    finally:
        for folder in (card.work/"flash", card.work):
            with contextlib.suppress(OSError):
                os.rmdir(folder)  # Never a tree: BIRD may still show in it.


def renew(flash, data, release, work, theme=None, *, folder=mounted):
    """Make the start fit the theme's installed number and this build. A theme
    that is gone, or does not work here, gives our menu and the reason."""
    if not theme and welcoming(flash):
        finish_welcome(flash, data, release, work, folder=folder)
        return None
    now = chosen(flash)
    theme = theme or now and now[0]
    if theme == HOME and not installed(data, HOME, release):
        if now:
            leave(flash, data, release, work)
        return None
    if not theme or now and now == (theme, installed(data, theme, release)):
        return None
    try:
        use(flash, data, release, theme, work, folder=folder)
        return None
    except (OSError, ValueError, KeyError, UnicodeError, StopIteration, subprocess.SubprocessError) as error:
        if chosen(flash):
            leave(flash, data, release, work)
        return str(error)


def switch_to(card, theme):
    """Ask for this theme's menu ("-": ours) now. Only what accepts or refuses it
    is done here, with nothing of the start written: the person is waiting."""
    u.require(card.charged(), "charge the battery first")
    now = chosen(card.flash)
    app, package, body = "-", None, None
    if theme == "-":
        signed(card.flash, card.data, card.running)
    else:
        fit = fitting(card.flash, card.data, card.running, theme, card.work, mounted)
        app, package, body = fit.app, fit.package, fit.body
    # Before the new menu starts: its players read the sounds then.
    look_sounds(card.data, card.work, theme, package, None if theme == "-" else app)
    note = card.work.parent/"bird"
    note.mkdir(exist_ok=True)
    # The new menu runs before the start holds its theme. A made theme's program
    # is taken from a tried file alone, so it waits here (plumage.h).
    tried = note/f"theme-start-{MADE_APP}.bird"
    if app == MADE_APP and theme != MADE:
        # Picked without a made theme: one tried earlier is not it. It stays on
        # a switch away, which needs it if the start can't be written.
        tried.unlink(missing_ok=True)
    if theme == MADE:
        tried.with_suffix(".new").write_bytes(body)
        os.replace(tried.with_suffix(".new"), tried)
    return ask_switch(card, app, theme, now)


def ask_switch(card, menu, pick, now, wall="-"):
    """For the supervisor: "menu pick back wall was". `back` is what the start
    names now; `wall` and `was` are the pictures behind our menu, the new one and
    that one: a kept picture's number, or "-" for the built-in one."""
    back, was = now or ("-", "-")
    note = card.work.parent/"bird"
    note.mkdir(exist_ok=True)
    (note/"theme-switch").write_text(f"{menu} {pick} {back} {wall} {was if back == PICTURE else '-'}\n")
    return SWITCH


def ask_picture(card, now, number):
    """The built-in menu with this kept picture behind it ("-": with its own)."""
    keep_sounds(card.data, card.work)  # A look's sounds go with it.
    return ask_switch(card, "-", "-" if number == "-" else PICTURE, now, number)


def chosen_sounds(card):
    """The sounds of the look the start names, whatever was tried since."""
    now = chosen_theme(card.flash)
    theme = now and now[0]
    app = theme and OWNERS.get(theme, theme)
    if app and app != PICTURE:
        look_sounds(card.data, card.work, theme, None if theme == MADE else mounted(app), app)
    else:
        keep_sounds(card.data, card.work)


def write_choice(card, theme):
    """`themes.py write`: make the next start show the menu that is up. It runs
    beside that menu and draws nothing; why it failed is left for the supervisor.
    Like update_home it only looks at the card, because a download may be writing."""
    import card_map
    from handheld import check_loader
    card.work = card.work.parent/HOME_WORK  # bird-update.py waits for this.
    why = card.work.parent/"bird/theme-why"
    try:
        why.unlink(missing_ok=True)
        card.work.mkdir(parents=True, exist_ok=True)
        now = chosen(card.flash)
        if theme == HOME and not installed(card.data, HOME, card.running):
            theme = "-"
        # A menu that stopped before anything was written: the start is right.
        if theme == "-" and not now and not welcoming(card.flash) or now == (theme, installed(card.data, theme, card.running)):
            chosen_sounds(card)  # A menu that never drew left its own.
            return 0
        u.require(card.charged(), "the battery is low")
        # A fault only in the updater's own unfinished files is no reason to stop:
        # nothing here touches them, and Updates moves them out of the way.
        faults = [f for f in card_map.look(card.volume)
                  if not all(name and card_map.OURS.match(name) for name in f[1:])]
        # A game that keeps rewriting a file can look like damage in both looks
        # (card_map.py wants quiet writers). The supervisor says when one ran.
        if faults and (card.work.parent/"bird/theme-played").exists():
            return LATER
        u.require(not faults, "copy saves off, then check on a computer")
        check_loader(card.disk)
        if theme == "-":
            card.change(leave, card.running, card.work)
            if now and now[0] == PICTURE:
                forget(card.data)  # The built-in picture was chosen.
        else:
            card.change(use, card.running, theme, card.work)
            if theme == PICTURE:
                forget(card.data, kept(card.data, chosen(card.flash)[1]))
        return 0
    except (OSError, ValueError, KeyError, UnicodeError, StopIteration, zlib.error,
            subprocess.SubprocessError) as error:
        print(f"bird theme: {theme} is not in the start: {error}", flush=True)
        with contextlib.suppress(OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
            why.parent.mkdir(exist_ok=True)
            why.write_text(f"{error}\n".upper())
            if theme == PICTURE and (found := pictures(card.data)):
                # The refused one goes, so that the one before is the newest again.
                now = chosen(card.flash)
                if not (now and now[0] == PICTURE and found[0] == kept(card.data, now[1])):
                    u.erase(found[:1])
            chosen_sounds(card)
        return 1
    finally:
        for folder in (card.work/"flash", card.work):
            with contextlib.suppress(OSError):
                os.rmdir(folder)


def choose_picture(card, desc_boot):
    """Show each picture that can be chosen. A takes it, B shows the next."""
    console = card.console
    now = chosen_theme(card.flash)
    signed_archive = start_archive(desc_boot/ARCHIVE)
    choices = []
    staged = card.data/STAGED
    ready = staged.is_file() and staged.stat().st_size == SCREEN[0]*SCREEN[1]*3  # Any other size is damage.
    if ready:
        choices.append(("YOUR PHOTO", u.regular(staged).read_bytes()))
    choices.append(("DARK BLUE", bytes(FLAT)*(SCREEN[0]*SCREEN[1])))
    choices.append(("BLACK", bytes(SCREEN[0]*SCREEN[1]*3)))
    if now:
        choices.append(("THE BUILT-IN PICTURE", None))
    for name, rgb in choices:
        if rgb is None:
            if not console.ask("USE THE BUILT-IN PICTURE BEHIND THE MENU?", "", "A  USE IT", "B  SHOW ANOTHER"):
                continue
            return lambda: ask_picture(card, now, "-")
        photo = name == "YOUR PHOTO"
        shade = name != "DARK BLUE"
        # What is on the screen already is not offered. A photo still is, for
        # its colours.
        if not photo and now == (PICTURE, number_of(fitted(signed_archive, rgb, shade=shade)[0])):
            continue
        note = ("THE CHOSEN MENU THEME IS LEFT",) if now and now[0] != PICTURE else ()
        hint = () if ready else ("FOR YOUR OWN: OPEN IT IN PHOTOS, PRESS SELECT",)
        if not console.ask(f"USE {name} BEHIND THE MENU?", "", *note, *hint, "", "A  USE IT", "B  SHOW ANOTHER"):
            continue
        # Off unless asked for, and only a photo has colours to give. They come
        # from the photo as it is, not from the plainer one the start shows.
        colors = None
        if photo and console.ask("COLOR THE MENU FROM IT TOO?", "",
                                                "A  YES", "B  NO, KEEP OUR OWN COLORS"):
            colors = menu_colors(rgb)
        base, content = fitted(signed_archive, rgb, colors, shade)
        if now == (PICTURE, number_of(base)):
            break

        # Kept now: the menu reads it from there, and the start is made from it.
        return lambda base=base: ask_picture(card, now, keep_picture(card.data, base, card.work))
    console.tell("NOTHING CHANGED")
    return None


def start_look(card):
    """Start with the look chosen on the page, from the next start on. Without a
    word on the screen: it is off by now, and nobody is asked anything."""
    from handheld import check_files, check_loader
    pending = card.data/CHOSEN_LOOK
    if welcoming(card.flash):
        if card.charged() and u.selected(card.flash/u.SELECTOR) == card.running:
            check_files(card.volume, card.data)
            check_loader(card.disk)
            card.change(finish_welcome, card.running, card.work)
        return
    if not os.path.lexists(pending):
        return
    theme = asked_look(card.data)[0]
    # A theme or picture chosen on the handheld wins over the card's.
    if theme and not chosen_theme(card.flash) and installed(card.data, theme):
        if not card.charged() or u.selected(card.flash/u.SELECTOR) != card.running:
            return  # Or an update waits for this restart: the next one has a go.
        u.erase([pending])  # First: what fails here is not tried again.
        check_files(card.volume, card.data)
        check_loader(card.disk)
        card.change(use, card.running, theme, card.work)
        print(f"bird theme: {theme} from the next start on", flush=True)
    elif os.path.lexists(pending):
        u.erase([pending])


def run(card, argv):
    from handheld import check_files, check_loader
    console, work = card.console, card.work
    name = "THE THEME"
    try:
        if argv[:1] == ["home"]:
            update_home(card, argv[1:] == ["again"])
            return 0
        if argv[:1] == ["write"] and len(argv) == 2:
            return write_choice(card, argv[1])
        if argv == ["renew"]:
            why = card.change(renew, card.running, work)
            print(f"bird theme: renewed: {why or 'fits'}", flush=True)
            return 0
        theme, = argv
        if theme == "start":
            start_look(card)
            return 0
        # Choosing on the handheld replaces what the card was made with.
        if theme != "failed" and os.path.lexists(card.data/CHOSEN_LOOK):
            u.erase([card.data/CHOSEN_LOOK])
        now = chosen(card.flash)
        if theme == "failed":
            if now and now[0] not in OWNERS and card.change(note_failed, card.running, work):
                print("bird theme: the start's note of Home is left out", flush=True)
                return 3  # Done, and no theme to tell the person about.
            if not now or now[0] not in OWNERS:
                return 1
            card.change(leave, card.running, work)
            print("bird theme: the person's own is left", flush=True)
            return 0
        if theme == "picture":
            name = "THE PICTURE"
            act = choose_picture(card, card.flash/"bird-releases"/card.running)
            if not act:
                return 0
            u.require(card.charged(), "charge the battery first")
            return act()
        lines = (card.data/"Bird/apps/installed.tsv").read_text(errors="replace").splitlines()
        name = next(f[5] for f in (line.split("\t") for line in lines) if f[:2] == ["app", theme] and len(f) == 6)
        # One package draws the converted theme it brings, or the person's own.
        kind = next((k for k, app in OWNERS.items() if app == theme), None)
        pick = kind if kind and os.path.lexists(card.data/FILES_OF[kind]) else theme
        here = now and now[0] in (theme, kind)
        if here and (now[0] == theme != pick or outdated(card.flash, card.data)):
            what = "THE NEW THEME FILE" if pick in OWNERS else "YOUR CHOICES IN "+name
            if console.ask(f"START WITH {what}?", "", "THE NEXT START SHOWS IT", "", "A  USE IT", "B  NEXT"):
                u.require(card.charged(), "charge the battery first")
                console.show("ONE MOMENT", "DO NOT TURN OFF")
                check_files(card.volume, card.data)
                check_loader(card.disk)
                card.change(use, card.running, pick, work)
                console.tell("THE NEXT START SHOWS IT")
                return 0
        if here:
            if not console.ask("GO BACK TO THE BUILT-IN MENU?", "", "A  GO BACK", "B  KEEP "+name):
                return 0
            return switch_to(card, "-")
        if not console.ask(f"USE {name}?", "", "A  USE IT", "B  CANCEL"):
            return 0
        return switch_to(card, pick)
    except (OSError, ValueError, KeyError, UnicodeError, StopIteration, json.JSONDecodeError, zlib.error,
            subprocess.SubprocessError) as error:
        print(f"bird theme: {error}", flush=True)
        if argv not in (["renew"], ["failed"], ["start"]):
            console.tell(f"{name} CAN NOT BE USED", str(error))
        return 1


if __name__ == "__main__":
    if len(sys.argv) != 2 and not (len(sys.argv) == 3 and sys.argv[1] in ("write", "home")):
        sys.exit(__doc__)
    from handheld import Card
    sys.exit(run(Card(), sys.argv[1:]))
