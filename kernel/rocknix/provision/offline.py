#!/usr/bin/env python3
"""Signed update rehearsal for layout A. Only operates on offline directory pairs."""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import zlib

from components import render_native, resolve, routes, SPLIT_SHA
from layout import STORAGE

# The loader new cards get, from kernel/uboot-fast/jump/build.sh (docs/LOADER_LOCK.md).
LOADER = "bceb0b64704ca33e9a5e345b991b37854a6352bf4e1be4549ed24169b06dee41"
LOADER_BYTES = 939_008
# Every loader a card may hold: SHA-256 and length. Nothing here writes one. Since
# build 26 KERNEL is two halves for two cores (held_core in tools/system/kernel.sh).
# The loaders before these can't read it, so no such build may name them.
LOADERS = {
    LOADER: LOADER_BYTES,
    # The one before it, which reads the same builds.
    "87feeab57be5239ff8b52d28d271304896911486a1c283db880b9dbb8c3bff28": 939_008,
}
# The largest stored kernel measured on a handheld, an LZ4 one. The zstd
# kernel is smaller. This loader's own limit is higher.
KERNEL_LIMIT = 17_563_981
CONTRACT = dict(schema="bird-offline-v1", model="anbernic,rg34xx-sp", soc="H700",
                layout="bird-layout-v1-A", state=1, packs=1, kernel="7.0.11",
                modules="7.0.11", key_epoch=1,
                bootloader=LOADER)
SELECTOR = "extlinux/extlinux.conf"
# The other selector, in the same form (docs/LOADER_SAFETY.md). During an update
# it names the new build and SELECTOR still the old one. Otherwise both say the
# same. A card without it never gets one here but from try_build().
SECOND = "extlinux/trial.conf"
# The RTC word an update arms for the new build's one try (kernel/bird-boot/boot.h).
# A spare build the locked loader may start (docs/LOADER_LOCK.md): one that has run,
# and never the one that is selected. It has to go before its build does, and without
# it all is as before.
SPARE_SELECTOR = "extlinux/spare.conf"
TRIAL_ARMED, TRIAL_TRIED, TRIAL_FAILED = 0x42545231, 0x42545232, 0x42545230
# Loaders in LOADERS that give a new build that try: 87feeab5 and bceb0b64, on every card with a split kernel.
FALLBACK_LOADERS = frozenset(("87feeab57be5239ff8b52d28d271304896911486a1c283db880b9dbb8c3bff28",
                              "bceb0b64704ca33e9a5e345b991b37854a6352bf4e1be4549ed24169b06dee41"))
SYSTEM = "ROCKNIX-SYSTEM"
SCRATCH = ".bird-write"
GAP = SCRATCH+"-gap"  # Holds the holes before a file's place, for a moment.
PLACE_ROOM = 64 << 20  # What others keep on BIRD-DATA meanwhile.
FAT_ATTRIBUTES = 0x80047210  # FAT_IOCTL_GET_ATTRIBUTES: FAT and exFAT answer.
# The revised screen's display tree and the start file that names it (docs/UNIT_SETUP.md).
# In update/, which no start reads whole and every earlier updater accepts.
PANEL2, PANEL2_TREE = "update/panel2.conf", "update/panel2.img"
# The RG SP's, on a trial card only. A name of its own, so that no build without its tree goes on it.
RG_SP, RG_SP_TREE = "update/rgsp.conf", "update/rgsp.img"
OTHER_STARTS = {PANEL2: PANEL2_TREE, RG_SP: RG_SP_TREE}
# The same start files with the memory card's fast mode (docs/CARD_1V8.md). A build has
# them for every screen or for none, and only the word differs, to the same length.
FASTER = {SELECTOR: "update/fast.conf", PANEL2: "update/panel2-fast.conf", RG_SP: "update/rgsp-fast.conf"}
CARD_USUAL, CARD_FAST = b"bird.card18=off", b"bird.card18=150"
PLACED = {"START", "KERNEL", "FAST", "dtb.img", "panel2.img", "rgsp.img", "bird-initramfs.cpio.gz", "bird.sqfs"}  # What every start reads whole.
# bird/ as one file with the menu's background beside it (packed.py). A release has these two or the folder.
PACK, PICTURE = "bird.sqfs", "launcher-base.xrgb"
# Start archives with an added theme's menu in place of ours (themes.py). They
# are made on the card and stay outside the signed release folders.
THEMES = "bird-menu"
THEME_FILE = r"([a-z0-9][a-z0-9-]{0,22}[a-z0-9]-[1-9][0-9]{0,8})\.cpio\.gz"
ROOM = "Bird/room-for-saves"
MARGIN = 4 << 20  # Also covers selector publication (<1 MiB).
PER_FILE = 128 << 10  # Allocation and directory allowance on removable media.
# BIRD is 128 MiB for good (dani, 2026-12-25), and an update puts a build beside
# the one it follows. So no build may take more than half of it, with a look's
# start archive (docs/UPDATE_SPACE_BUDGET.md). sign_build refuses a larger one.
BOOT_ROOM = 56 << 20
THEME_GROWTH = 2 << 20  # What an added theme's start archive may have over the build's own.
FULL_SHA = "5b3c58214717e545173cd00cc2e0d048a8a0b7bc949790a01d5296d3a48af83a"
PRESCAN = "658d99c83c42772b557366eb6deec34250d0a065d99822151c060f44038d050c"
SLAB = "d47d5a74235153449a94c18aeac5894cb87bcfec5ccb3bdc4e496e025dc480c3"
HDMI_OFF = "e6458c1fc25cfeeeab3d496443df647b44fad8179175b5a198a5b6e1a49397a2"
BOARD_DTB = "f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31"
PAIRINGS = {(PRESCAN, HDMI_OFF, FULL_SHA), (PRESCAN, HDMI_OFF, SPLIT_SHA),
            (SLAB, BOARD_DTB, FULL_SHA)}
REQUIRED_INPUTS = set("""KERNEL dtb.img ROCKNIX-SYSTEM ROCKNIX-STORAGE usr/bin/autostart
initramfs/init rocknix-singleadc-joypad.ko initramfs/busybox PortMaster.zip PortMaster/pugwash
PortMaster/PortMaster.sh PortMaster/mod_ROCKNIX.txt PortMaster/funcs.txt PortMaster/harbourmaster""".split())
INPUT_SETS = (REQUIRED_INPUTS, REQUIRED_INPUTS | {"source-kernel-trim1-lz4.tsv"})
# What a build from tools/system names (card.py INPUT_PATHS). One-build only.
SOURCE_INPUTS = frozenset("""KERNEL dtb.img ROCKNIX-SYSTEM ROCKNIX-STORAGE bird/bird-autostart
initramfs/init initramfs/busybox linux/config linux/modules.builtin linux/rocknix-singleadc-joypad.c""".split())


def compatible(files, managed, *, release=None, pinned=True):
    size, kernel = files["KERNEL"]
    require(0 < size <= KERNEL_LIMIT, "kernel exceeds loader limit")
    pairing = kernel, files["dtb.img"][1], managed[SYSTEM][1]
    if not pinned:
        pass  # A signed build description, not a lab triple, vouches for these bytes.
    else:
        require(pairing in PAIRINGS,
                "unverified kernel, DTB or SYSTEM for this loader, use a matched OS build")
    # Even the smallest map leaves more space above ramdisk_addr_r
    # than the entire boot volume. Account separately for live FAT space.
    require(0 < files["bird-initramfs.cpio.gz"][0] <= 128 << 20,
            "invalid initramfs length")
    require(0 < files[SELECTOR][0] < 0x100000, "selector exceeds PXE window")


def bundle_entries(bundle, signed):
    names = {"boot", "runtime"}
    if signed:
        names.update(("update.json", "update.sig"))
    require({p.name for p in bundle.iterdir()} == names, "unexpected bundle member")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def regular(path):
    require(path.is_file() and not path.is_symlink(), f"expected regular file {path}")
    return path


READ = None  # The handheld updater counts bytes here to show it is working.


def record(path):
    h = hashlib.sha256()
    with regular(path).open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
            if READ:
                READ(len(part))
    return [path.stat().st_size, h.hexdigest()]


def owned_directories(files):
    directories = {parent.as_posix() for k in files for parent in Path(k).parents}
    if "components.json" in files:
        directories.add("packs")  # The builder also creates this for an empty selection.
    return directories


SHORT = re.compile(r"[A-Z0-9_~-]{1,8}(\.[A-Z0-9_~-]{1,3})?")


def half_deleted(name, listed):
    """FAT keeps a long name in entries before the short one, and they can lie in
    two sectors. After a cut between the two a file or folder that was being
    deleted has only the short name: DTB.IMG, BIRD-I~1.GZ."""
    parts = name.split("/")
    return any(len(parts) == len(known) and all(
        a == b or SHORT.fullmatch(a) and a[0] == b.lstrip(".")[0].upper() for a, b in zip(parts, known))
        for known in (k.split("/") for k in listed if k != "."))


def inventory_paths(root, *, managed=None, interrupted=False, deleting=False):
    require(root.is_dir() and not root.is_symlink(), "missing component tree")
    folded = set()
    allowed = owned_directories(managed) if managed is not None else None
    # Unlike glob, propagate directory read errors. Never retire or publish
    # an unknown directory, even when it contains no files to hash.
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                p = Path(entry.path)
                name = p.relative_to(root).as_posix()
                cut = deleting and half_deleted(name, managed if entry.is_file() else allowed)
                require(not entry.is_symlink() and (cut or re.fullmatch(r"[a-zA-Z0-9_./-]+", name))
                        and not p.name.endswith(".") and name.lower() not in folded, "unsafe path")
                folded.add(name.lower())
                if entry.is_dir():
                    require(allowed is None or name in allowed or cut, "unexpected installed directory")
                    pending.append(p)
                elif interrupted and name in (SCRATCH, GAP):
                    regular(p)  # Always discarded, never reusable payload.
                else:
                    yield name, p


def inventory(root, *, managed=None, interrupted=False):
    entries = inventory_paths(root, managed=managed, interrupted=interrupted)
    return {name: record(path) for name, path in entries}


def release_id(value):
    require(isinstance(value, str) and re.fullmatch(r"v[0-9][a-zA-Z0-9_.-]{0,62}", value) and ".." not in value
            and not value.endswith("."),
            "bad release ID")
    return value


def plain_selector(selector):
    """(the selector as the build signed it, the theme it starts or None). A
    chosen theme changes one thing: which file the INITRD line names."""
    return without_theme(regular(selector).read_bytes())


def without_theme(text):
    found = re.findall(rf"(?m)^[ ]*INITRD /{THEMES}/([^/\s]+)/{THEME_FILE}$".encode(), text)
    if len(found) != 1 or text.count(f"/{THEMES}/".encode()) != 1:
        return text, None
    name, theme = found[0]
    return text.replace(b"/%s/%s/%s.cpio.gz" % (THEMES.encode(), name, theme),
                        b"/bird-releases/%s/bird-initramfs.cpio.gz" % name), theme.decode()


def selected(selector):
    return selected_release(plain_selector(selector)[0])


def selected_release(plain):
    text = plain.decode()
    ids = re.findall(r"\bbird_release=(\S+)", text)
    require(len(ids) == 1, "invalid selector")
    name = release_id(ids[0])
    for directive, files in (("LINUX", ("KERNEL",)), ("FDT", ("dtb.img", *OTHER_STARTS.values())),
                             ("INITRD", ("bird-initramfs.cpio.gz",))):
        values = re.findall(rf"^\s*{directive}\s+(\S+)", text, re.M | re.I)
        require(len(values) == 1 and values[0] in [f"/bird-releases/{name}/{file}" for file in files],
                "split selector")
    return name


def second_panel(text, release, name=PANEL2):
    """A build's start file for another screen or handheld: the same but for the tree."""
    # Earlier updaters require the same arguments for both trees. Neither
    # selector may name a panel until both can change together.
    require(b"bird.panel=" not in text, "a build with two trees cannot name a panel")
    tree = f"/bird-releases/{release}/dtb.img".encode()
    require(text.count(tree) == 1, "invalid selector")
    return text.replace(tree, f"/bird-releases/{release}/{OTHER_STARTS[name]}".encode())


def faster(text):
    """A start file that asks for the memory card's fast mode, made from the usual one."""
    require(text.split().count(CARD_USUAL) == 1 and text.count(b"bird.card18=") == 1, "no usual card speed to change")
    return text.replace(CARD_USUAL, CARD_FAST)


def check_speeds(boot, files, own, loader):
    """Both speeds of the card for each screen, or one for all."""
    both = CARD_USUAL in own.split()
    for start, fast in FASTER.items():
        require((fast in files) == (both and start in files)
                and (fast not in files or (boot/fast).read_bytes() == faster((boot/start).read_bytes())),
                "invalid start file for the fast card")
    require(not both or loader and CARD_FAST+b"\0" in loader, "START does not know the fast card")


def check_panel(text, release, read_tree):
    """Before writing a selector, compare its optional word with the tree it starts.
    Read nothing from a selector as a path. Only single-tree builds use the word."""
    if b"bird.panel" not in text:
        return
    import board_tree
    model = board_tree.named(text)
    if model:
        paths = re.findall(rb"(?m)^ *FDT (\S+)$", text)
        require(paths == [f"/bird-releases/{release_id(release)}/dtb.img".encode()],
                "bird.panel needs the build's own tree")
        require(model == board_tree.panel(read_tree()), "bird.panel disagrees with the device tree")
    return model


def panel_on_card(flash, text):
    """Check the bytes that are about to become a live, trial or spare selector."""
    if b"bird.panel" not in text:
        return
    release = selected_release(without_theme(text)[0])
    root = flash/"bird-releases"/release
    require(not root.parent.is_symlink() and not root.is_symlink(), "unsafe device tree path")
    check_panel(text, release, lambda: read_board(root))


def read_board(boot):
    path = regular(boot/"dtb.img")
    require(path.stat().st_size <= 256 << 10, "device tree too large for START")
    return path.read_bytes()


def start_file(flash):
    """Which start file of its build this card uses. The one it starts with is the
    only record of its screen and of its card's speed. Without a readable one: the
    original screen's at the usual speed, and the held keys ask the screen again."""
    try:
        name = selected(flash/SELECTOR)
        text = (flash/SELECTOR).read_bytes()
    except (OSError, ValueError):
        return SELECTOR
    found = SELECTOR
    for start, tree in OTHER_STARTS.items():
        if f"/bird-releases/{name}/{tree}".encode() in text:
            found = start
    # Builds before the choice have one start file, and it may ask for the fast mode.
    fast = FASTER[found]
    return fast if CARD_FAST in text.split() and os.path.lexists(flash/"bird-releases"/name/fast) else found


def start_in(flash, desc):
    """The start file of another build for this card: the same screen, and the same speed
    if that build has it. None if it doesn't have this screen."""
    name = start_file(flash)
    screen = next((usual for usual, fast in FASTER.items() if name == fast), name)
    try:
        fast = CARD_FAST in (flash/SELECTOR).read_bytes().split()
    except OSError:
        fast = False
    return FASTER[screen] if fast and FASTER[screen] in desc["boot"] else screen if screen in desc["boot"] else None


def fits_screen(flash, desc):
    name = start_in(flash, desc)
    require(name, "this version does not support this handheld's screen")
    return name


def card_speed(flash, data, public, fast):
    """Choose the memory card's speed for every start from now on. The theme stays."""
    desc = installed_build(flash, data, public)
    require(FASTER[SELECTOR] in desc["boot"], "this version has one card speed")
    require(not pending(flash), "restart first")
    text = regular(flash/SELECTOR).read_bytes()
    had, want = (CARD_USUAL, CARD_FAST) if fast else (CARD_FAST, CARD_USUAL)
    if want not in text.split():
        require(text.count(had) == 1, "damaged selector")
        text = text.replace(had, want)
        check_selector_scratch(flash)
        ready(flash)
        switch(flash, lambda: io.BytesIO(text), [len(text), hashlib.sha256(text).hexdigest()])
        require(installed_build(flash, data, public) == desc, "the choice failed")
    return dict(action="card speed", fast=fast, release=desc["release"])


# Optional parts (docs/CHOICES.md). One description lists every pack of a build
# and what each needs; a card holds any of them.
PACK_ID = "[a-z0-9-]{1,40}"
# "bird-choices 1", then one line a part: its name, or -name when the card left
# it out. Unsigned. The page pads it with spaces to a fixed size (docs/CHOICES.md).
CHOICES = "Bird/choices.txt"
CHOICES_LIMIT = 4096  # For every reader: a longer file counts as damaged.
# Comes with the parts that need it and goes with the last of them. No one chooses it.
AUTOMATIC = {"retroarch"}
# {file of a build: part that now holds what SYSTEM had before it}. The file is
# in the signed boot list, which every updater and the rescue tool already read.
MOVED = {"update/lib32-in-part": "compat32"}  # usr/lib32, after build 22.


def pack_file(name):
    return f"packs/{name}.birdpack"


def check_needs(needs):
    require(isinstance(needs, dict) and all(
        re.fullmatch(PACK_ID, name) and isinstance(wants, list) and all(w in needs for w in wants)
        for name, wants in needs.items()), "invalid pack list")


def closure(needs, chosen):
    """The chosen packs this build has, with everything they need."""
    pending, found = [name for name in chosen if name in needs], set()
    while pending:
        name = pending.pop()
        if name not in found:
            found.add(name)
            pending.extend(needs[name])
    return found


def present_packs(desc, runtime):
    return {name for name in desc.get("packs", {}) if os.path.lexists(runtime/pack_file(name))}


def with_packs(desc, parts):
    """The signed runtime files of a card holding these parts."""
    left_out = {pack_file(name) for name in desc.get("packs", {}) if name not in parts}
    return {k: v for k, v in desc["runtime"].items() if k not in left_out}


def chosen_packs(data):
    """(chosen, left out) names, or None when the file is missing or damaged."""
    try:
        path = regular(data/CHOICES)
        require(path.stat().st_size <= CHOICES_LIMIT, "oversized choices")
        text = path.read_bytes().decode("ascii")
    except (OSError, ValueError):
        return None
    header, *lines = [line.rstrip(" \t\r") for line in text.split("\n")]
    lines = [line for line in lines if line]
    if not text.endswith("\n") or header != "bird-choices 1" or \
            not all(re.fullmatch("-?" + PACK_ID, line) for line in lines):
        return None
    left = {line[1:] for line in lines if line[0] == "-"}
    return {line for line in lines if line[0] != "-"} - left, left


def wanted_packs(data, desc, running_runtime, running=None, add=()):
    """What a card should hold of build desc. Only what it left out is dropped:
    a part it never heard of was in the build it has, unless the signed layout
    calls it an extra. With a missing or damaged file, the parts that the running
    build (desc itself, when not given) could hold and doesn't are left out:
    they may have been deleted."""
    needs = desc.get("packs", {})
    read = chosen_packs(data)
    chosen, left = read or (set(), set())
    default = set(needs) - set(desc.get("extras", ()))
    if read is None:
        default -= set((running or desc).get("packs", {}))
    held = present_packs(desc, running_runtime)
    wanted = closure(needs, (chosen | set(add) | ((default | held) - left)) - AUTOMATIC)
    # What the running build still had in SYSTEM comes along with the part that
    # used it, also onto a card that left the new part out while it cost nothing.
    for file, part in MOVED.items():
        if (file in desc.get("boot", {}) and file not in (running or desc).get("boot", {})
                and needs.get(part) and needs[part][0] in wanted):
            wanted = closure(needs, wanted | {part})
    return wanted


def new_packs(data, desc, running):
    """Parts to ask about: those no build before had and this card was never
    asked about. With an unreadable list also what the card lacks, so that a
    lost file is not written down as somebody's choice."""
    read = chosen_packs(data)
    if read is None:
        wanted = wanted_packs(data, desc, data/"Bird/runtime"/running["release"], running)
        return sorted(set(desc.get("packs", {})) - wanted - AUTOMATIC)
    chosen, left = read
    return [name for name in desc.get("extras", ())
            if name not in chosen | left | set(running.get("packs", {})) | AUTOMATIC]


def note_choices(data, desc, wanted):
    """Write down every part of this build, so the menu and the next update know
    what was left out. Lines about other parts stay."""
    chosen, left = chosen_packs(data) or (set(), set())
    left = (left | set(desc["packs"])) - wanted
    chosen = (chosen | wanted) - left
    lines = sorted([*chosen, *("-" + name for name in left)], key=lambda x: x.lstrip("-"))
    body = "".join(line + "\n" for line in ["bird-choices 1", *lines]).encode()
    if len(body) > CHOICES_LIMIT:  # What is on the card needs no line.
        body = "".join(line + "\n" for line in ["bird-choices 1", *(x for x in lines if x[0] == "-")]).encode()
        require(len(body) <= CHOICES_LIMIT, "too many choices")
    target, temp = data/CHOICES, data/(CHOICES + ".new")
    if os.path.lexists(target) and regular(target).read_bytes() == body:
        return
    drop(temp)
    with temp.open("xb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    put_over(temp, target)


# A build's own second part of the loader, beside its kernel (kernel/bird-boot/agreement.h).
# The locked part refuses one that asks for more than its version, so no updater installs it.
START, START_VERSION, START_WORD = "START", 2, b"bird.start=1"
# By what a START asks for, the first build whose updater takes it. 22 and 23 stop at 1.
START_SINCE = {1: 0, 2: 24}
# The split kernel beside the whole one, which U-Boot can start too (docs/KERNEL_SPLIT.md). In no
# build yet. Only a START with this name in it knows of two, and the first updater that takes them is 37's.
FAST, FAST_KNOWN, FAST_SINCE = "FAST", b"bird,boot-form\0", 37


def check_start(boot, files, own):
    """A build has a START exactly when its selector says so: the word is what
    tells the loader that a missing one is a fault (docs/LOADER_LOCK.md)."""
    require((START in files) == (START_WORD in own.split()), "START and bird.start=1 come together")
    if START not in files:
        return None
    data = regular(boot/START).read_bytes()
    require(64 < len(data) <= 1 << 20, "invalid START")
    magic, total, version, size, entry, _ = struct.unpack_from("<IIIIQI", data)
    require(version <= START_VERSION, "this build needs a newer loader")
    require(magic == 0x54525453 and size == len(data) and total == zlib.crc32(data[8:])
            and 0x4a100040 <= entry < 0x4a100000 + size and not entry & 3, "invalid START")
    return data


def check_kernels(boot, files, start):
    """Which file is the kernel that START takes. With two, the other has to be one that U-Boot reads."""
    require((FAST in files) == (start is not None and FAST_KNOWN in start), "START and the number of kernels don't belong together")
    if FAST not in files:
        return "KERNEL"
    with regular(boot/"KERNEL").open("rb") as src:
        require(src.read(4) == bytes.fromhex("28b52ffd"), "U-Boot can't start this KERNEL")
    return FAST


# Behind a start archive may stand the part of the kernel that arrives after the
# menu, with these 64 bytes in front (tools/kernel-split/split.py): a name, its
# size, the KERNEL it belongs to and its own sum. Linux finds it from the end.
LATE, LATE_HEAD, LATE_PAGE = b"BIRDLATE", 64, 4096
# The headers for two and four cores have the same last 16 bytes (kernel/bird-boot/pair.h).
HALVES = bytes.fromhex("5b2a4d1838000000") + b"arm64-2\0"
FRAMED = HALVES[:8] + b"arm64-f\0"


def apart(archive):
    """(the start archive, the kernel's late part with its 64 bytes or None)"""
    for at in range(LATE_PAGE - LATE_HEAD, len(archive), LATE_PAGE):
        if archive.startswith(LATE, at):
            late = archive[at:]
            require(len(late) == LATE_HEAD + int.from_bytes(late[8:16], "little")
                    and hashlib.sha256(late[LATE_HEAD:]).digest()[:16] == late[48:64], "damaged start archive")
            return archive[:at], late
    return archive, None


def belong(head, digest, late):
    """Does the KERNEL that begins with head and has this sha256 fit its late part, or having none?

    With another kernel's part, or without its own, Linux restarts before the
    menu, and U-Boot starts the same two files again."""
    size = int.from_bytes(head[48:56], "little") if head[:16] in (HALVES, FRAMED) else 0
    if late is None:
        return not size
    return LATE_HEAD + size == len(late) and late[16:48].hex() == digest


def middle(head):
    """So many bytes in front of the start archive are this KERNEL's (kernel/bird-boot/pair.h). Mostly 0."""
    return int.from_bytes(head[60:64], "little") if head[:16] in (HALVES, FRAMED) else 0


def check_frames(start, head, archive=None):
    """Only the split kernel beside the whole one may use frames.c."""
    framed = head[:16] == FRAMED
    require(framed == (start is not None and FRAMED in start), "START and the kernel frame format don't match")
    before = middle(head)
    if archive is not None and before:
        require((archive[16:24] == b"BMIDDLE2") == framed, "FAST and the middle part don't match")
    if not framed:
        return
    require(int.from_bytes(start[8:12], "little") == 2 and FAST_KNOWN in start
            and b"bird,middle\0" in start and len(head) >= 64 and before,
            "four cores need FAST and a middle part")
    image, count = struct.unpack_from("<2I", head, 16)
    require(0 < count <= 128 and count == -(-image // 65536), "invalid FAST frame count")
    if archive is not None:
        require(before % 4096 == 0 and archive.startswith(b"\x1f\x8b", before),
                "FAST and the middle part don't match")


def laid(files):
    """The order in which a build's files go onto the card. START reads the chains of FAST and the start archive with one
    command if nothing long lies between them, so the whole kernel comes first. The tree and then the selector follow the
    archive, and their chains lie in one piece that START has by then. .complete ends a build."""
    return sorted(files, key=lambda name: (name == ".complete", name != "KERNEL", name))


def together(archive, late):
    """The other way round. The late part always starts a page and ends the file."""
    return archive if late is None else archive + bytes(-(len(archive) + LATE_HEAD) % LATE_PAGE) + late


def validate(boot, runtime, *, slot=None, expected=None, pinned=True, needs=None):
    signed = expected
    if signed is not None:
        needs = signed.get("packs")
    files = inventory(boot, managed=expected["boot"] if expected is not None else None)
    managed = inventory(runtime, managed=expected["runtime"] if expected is not None else None)
    if expected is not None:
        # Don't interpret or decompress a download whose bytes aren't signed.
        listed = expected["runtime"] if needs is None else with_packs(
            expected, {name for name in needs if pack_file(name) in managed})
        require(files == expected["boot"] and managed == listed, "altered bundle")
    release = selected(boot/SELECTOR)
    require(plain_selector(boot/SELECTOR)[1] is None, "a build starts its own menu")
    own = (boot/SELECTOR).read_bytes()
    for start, tree in OTHER_STARTS.items():
        require(tree.encode() not in own and (start in files) == (tree in files)
                and (start not in files or (boot/start).read_bytes() == second_panel(own, release, start)),
                "invalid start file for the revised screen")
    # Both have the revised screen, and a card can't tell them apart yet.
    require(not (PANEL2 in files and RG_SP in files), "a build for the RG34XX-SP and the RG SP at once")
    loader = check_start(boot, files, own)
    panel = check_panel(own, release, lambda: read_board(boot))
    require(not panel or loader and b"bird.panel=" + panel + b"\0" in loader, "START does not know this panel word")
    check_speeds(boot, files, own, loader)
    split = check_kernels(boot, files, loader)
    manifest = "deploy-manifest.tsv"
    require((boot/".complete").read_text().strip() == files[manifest][1], "damaged completion marker")
    rows = [line.split("\t") for line in (boot/manifest).read_text().splitlines()]
    require([r for r in rows if r[0] == "release"] == [["release", release]]
            and rows[0] == ["schema", "bird-deploy-v1"], "manifest release")
    expected = {}
    inside = {}
    inputs = set()
    for r in rows:
        if r[0] == "packed":
            require(len(r) == 5 and re.fullmatch("bird/[A-Za-z0-9._/-]+", r[1]) and r[1] not in inside,
                    "invalid packed file")
            inside[r[1]] = [int(r[3]), r[4]]
        if r[0] == "input":
            require(len(r) == 6 and r[1] not in inputs and re.fullmatch("[0-7]{3}", r[2])
                    and re.fullmatch("[0-9]+", r[3]) and re.fullmatch("[0-9a-f]{64}", r[4])
                    and r[5], "invalid manifest input")
            inputs.add(r[1])
        if r[0] == "file":
            require(len(r) == 5 and r[1] not in expected, "duplicate payload")
            expected[r[1]] = [int(r[3]), r[4]]
    # The trial kernels use just one of post-flash.sh's optional authorities.
    require(inputs in INPUT_SETS or not pinned and inputs == SOURCE_INPUTS,
            "manifest inputs incompatible with boot hook")
    require(bool(inside) == (PACK in expected) == (PICTURE in expected)
            and not (inside and any(name.startswith("bird/") for name in expected)), "bird/ and its pack are mixed")
    require({"KERNEL", "dtb.img", "bird-initramfs.cpio.gz", "post-flash.sh", "mount-storage.sh",
             "bird/bird-launcher", "bird/bird-device-contract.tsv", SELECTOR} <= expected.keys() | inside.keys()
            and expected == {k:v for k,v in files.items() if k not in (manifest, ".complete")},
            "payload inventory mismatch")
    for name in files:
        require(name in {manifest, ".complete", "KERNEL", "dtb.img", "bird-initramfs.cpio.gz",
                         "post-flash.sh", "mount-storage.sh", "SYSTEM", "bird-rescue", SELECTOR, PACK, PICTURE,
                         FAST, "START"}  # The loader's replaceable part (docs/LOADER_LOCK.md).
                or name.startswith(("bird/", "update/")), "unexpected boot member")
        with (boot/name).open("rb") as src:
            require(src.read(12)[4:] != b"eGON.BT0", "bootloader in OS payload")
    compatible(files, managed, release=release, pinned=pinned)
    # What is in the pack is compared with its rows before the build is signed.
    # After that the signed digest of the pack says the same, and nothing opens it.
    body = lambda name: regular(boot/name).read_bytes()
    if inside and signed is None:
        import packed
        body = packed.check(boot/PACK, rows, lambda data: hashlib.sha256(data).hexdigest()).__getitem__
    readable = signed is None or not inside
    archive, late = apart(regular(boot/"bird-initramfs.cpio.gz").read_bytes())
    with (boot/split).open("rb") as src:
        head = src.read(64)
    check_frames(loader, head, archive)
    require(belong(head, files[split][1], late), "the kernel's two parts don't belong together")
    with gzip.open(io.BytesIO(archive)) as src:
        overlay = src.read((16 << 20) + 1)
    require(len(overlay) <= 16 << 20 and
            overlay.count(f"BIRD_LOADER_RELEASE={release}\n".encode()) == 1 and
            (not readable or f"RELEASE_ID={release}" in body("bird/supervisor.sh").decode().splitlines()),
            "wrong initramfs or supervisor release binding")
    for name, artifact in (("KERNEL", files["KERNEL"]), ("dtb.img", files["dtb.img"]),
                           (SYSTEM, managed[SYSTEM])):
        declared = [[int(r[3]), r[4]] for r in rows if r[:2] == ["input", name]]
        require(declared == [artifact], f"{name} mismatch")
    contract = body("bird/bird-device-contract.tsv").decode().splitlines() if readable else None
    if slot is not None:
        require(slot in (2, 3), "unsupported SYSTEM slot")
        hook = (boot/"post-flash.sh").read_text().splitlines()
        for prefix, value in (("SYSTEM_SOURCE=", slot), ("STORAGE_SOURCE=", 5)):
            require([x for x in hook if x.startswith(prefix)] == [prefix+f"/dev/mmcblk0p{value}"],
                    "wrong SYSTEM or STORAGE binding")
    for key, value in (("dtb.compatible", CONTRACT["model"]), ("kernel.release", CONTRACT["kernel"]),
                       ("storage.content_device", "/dev/mmcblk0p6" if slot else "/dev/mmcblk0p2"),
                       ("storage.root_device", "/dev/mmcblk0p5" if slot else "/birddata/"+STORAGE)):
        require(not readable or [line for line in contract if line.startswith(key+"\t")] ==
                [key+"\tstring\t"+value], "wrong device or ABI")
    if signed is None:
        # The early start mounts what this line names. A signed build that is
        # already on a card keeps passing, so an update can still replace it.
        root = "/dev/mmcblk0p5" if slot else "/birddata/"+STORAGE
        require([x for x in (boot/"mount-storage.sh").read_text().splitlines()
                 if x.startswith("STORAGE_IMAGE=")] == ["STORAGE_IMAGE="+root], "wrong storage image in mount-storage.sh")
    options = []
    if needs is not None:
        check_needs(needs)
        optional = {pack_file(name) for name in needs}
        require(SYSTEM in managed and managed.keys() <= optional | {SYSTEM}, "unlisted pack")
        require(signed is not None or optional <= managed.keys(), "sign a build with every pack")
    elif "components.json" in managed:
        plan = json.loads((runtime/"components.json").read_bytes())
        options, packs = resolve(plan["options"])
        require(encode(plan) == encode(dict(schema=1, release=release, options=options, packs=packs)),
                "incompatible pack set")
        require(set(managed) == {SYSTEM, "components.json", *(f"packs/{p}.birdpack" for p in packs)},
                "missing or unexpected pack")
    else:
        require(set(managed) == {SYSTEM}, "unmanaged runtime")
    if managed[SYSTEM][1] == SPLIT_SHA and readable:
        require("components.json" in managed, "split SYSTEM needs explicit selection")
        runner = body("bird/run-content.sh").decode()
        expected_routes = routes(options, {p:managed[f"packs/{p}.birdpack"][1] for p in packs})
        actual = "\n".join(line for line in runner.splitlines() if ") bird_mount_provider " in line)
        require(actual == expected_routes and f"/Bird/runtime/{release}/packs/" in runner and
                "&& bird_prepare_provider && start_display_and_services" in runner,
                "provider bindings differ from signed selection")
    native = "bird/core-routes.tsv"
    if readable and native in files | inside:
        require(managed[SYSTEM][1] == SPLIT_SHA and
                0 < (files | inside)[native][0] < 16384, "native routes require a split SYSTEM")
        raw = body(native)
        facts = {}
        try:
            for row in raw.decode("ascii").splitlines()[1:]:
                _, core, pack, _, binary, info = row.split("\t")
                leaf = f"usr/lib/libretro/{core}_libretro."
                known = facts.setdefault(pack, {leaf+"so": binary, leaf+"info": info})
                require(known == {leaf+"so": binary, leaf+"info": info},
                        "inconsistent native provider identity")
            hashes = {p:managed[f"packs/{p}.birdpack"][1] for p in packs}
            require(raw == render_native(release, options, hashes, facts).encode("ascii"),
                    "native routes differ from signed selection")
        except (ValueError, KeyError) as err:
            raise ValueError("invalid native route table") from err
    tree = dict(release=release, boot=files, runtime=managed, options=options)
    if needs is not None:
        # A card that holds only some packs is still this build.
        tree.update(runtime=signed["runtime"] if signed is not None else managed, packs=needs)
    return tree


def paths(flash, data, name):
    return flash/"bird-releases"/release_id(name), data/"Bird/runtime"/name


def check_layout(flash, data):
    for p in (flash, data, flash/"bird-releases", flash/"extlinux", data/"Bird", data/"Bird/runtime"):
        require(p.is_dir() and not p.is_symlink(), "bad mount or managed directory")
    require(not any(p.name.lower().lstrip(".").startswith("bird-dev") for p in flash.iterdir())
            and not any("dev-current" in p.name.lower() for p in (flash/"bird-releases").iterdir()),
            "development state present")
    require(regular(data/"Bird/layout").read_text().strip() == CONTRACT["layout"], "wrong card layout")
    state = regular(data/STORAGE)
    with state.open("rb") as f:
        f.seek(1080)
        # A later build may let it grow, and this one still has to work after going back.
        require(state.stat().st_size >= 256*1024**2 and f.read(2) == b"\x53\xef", "missing STORAGE")


def current(flash, data):
    check_layout(flash, data)
    name = selected(flash/SELECTOR)
    boot, runtime = paths(flash, data, name)
    active = validate(boot, runtime)
    require(active["release"] == name and (boot/SELECTOR).read_bytes() == (flash/SELECTOR).read_bytes(),
            "damaged selector")
    return active


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sign(flash, data, bundle, key):
    bundle_entries(bundle, False)
    old = current(flash, data)
    new = validate(bundle/"boot", bundle/"runtime")
    require(old["release"].lower() != new["release"].lower(), "release ID reused")
    # Empty directories have no digest. Reject an unowned one before signing,
    # without reading the payload a second time.
    for tree in ("boot", "runtime"):
        names = {name for name, _ in inventory_paths(bundle/tree, managed=new[tree])}
        require(names == new[tree].keys(), "bundle changed before signing")
    body = encode(dict(contract=CONTRACT, base=old, target=new))
    signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key], input=body)
    for name, buf in (("update.json", body), ("update.sig", signature)):
        with (bundle/name).open("xb") as f:
            f.write(buf)


def signed_transition(bundle, public):
    # Recovery needs the signed inventory even if the download was lost.
    for name, limit in (("update.json", 1 << 20), ("update.sig", 8192)):
        require(0 < regular(bundle/name).stat().st_size <= limit, "invalid update metadata size")
    body = regular(bundle/"update.json").read_bytes()
    subprocess.run(["openssl", "dgst", "-sha256", "-verify", public,
                    "-signature", regular(bundle/"update.sig")], input=body,
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    meta = json.loads(body)
    # JSON true and 1.0 compare equal to Python's 1 but are not valid epochs.
    require(isinstance(meta, dict) and meta.keys() == {"contract", "base", "target"}
            and encode(meta["contract"]) == encode(CONTRACT) and body == encode(meta),
            "incompatible update")
    for side in ("base", "target"):
        release = meta[side]
        require(isinstance(release, dict) and release.keys() == {"release", "boot", "runtime", "options"}
                and isinstance(release["options"], list)
                and all(isinstance(k, str) for k in release["options"]), "invalid signed release")
        for key in ("boot", "runtime"):
            files = release[key]
            require(isinstance(files, dict) and all(
                isinstance(v, list) and len(v) == 2 and type(v[0]) is int and v[0] >= 0
                and isinstance(v[1], str) and re.fullmatch("[0-9a-f]{64}", v[1])
                for v in files.values()), "invalid signed inventory")
    require(release_id(meta["base"]["release"]).lower() !=
            release_id(meta["target"]["release"]).lower(), "same release")
    return meta


def match_selection(plan, target):
    """The verifying trust domain owns the SYSTEM pin, never the plan or ZIP."""
    import selection

    selection.validate(plan)
    managed = target["runtime"]
    # Neither a legacy full SYSTEM nor a release name identifies a fixed
    # source build profile or its languages.
    require(plan["profile"] == "packs" and SYSTEM in managed and managed[SYSTEM][1] == SPLIT_SHA
            and "components.json" in managed, "no verified selection binding for this SYSTEM profile")
    options, packs = resolve(plan["options"])
    require(target["options"] == options
            and set(managed) == {SYSTEM, "components.json", *(f"packs/{p}.birdpack" for p in packs)},
            "signed update differs from requested provider selection")


def verify(bundle, public, *, plan=None):
    bundle_entries(bundle, True)
    meta = signed_transition(bundle, public)
    target = meta["target"]
    require(validate(bundle/"boot", bundle/"runtime", expected=target) == target, "altered bundle")
    if plan is not None:
        match_selection(plan, target)
    return meta


def sync_volume(path):
    """All of it at once. Flushing a directory first put a renamed file's entry
    on the card before its first cluster was in it (docs/ONE_BUILD_UPDATE.md).
    On FAT and exFAT syncfs leaves the card's own write cache alone. The fsync
    after it empties that, and does nothing on a card without one."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if sys.platform == "linux":  # Physical writers run on Linux only.
            import ctypes
            if ctypes.CDLL(None, use_errno=True).syncfs(fd) != 0:
                code = ctypes.get_errno()
                raise OSError(code, os.strerror(code), str(path))
        os.fsync(fd)
    finally:
        os.close(fd)


def erase(paths, done=lambda: None, strict=True):
    """Delete files and empty folders, so that no name on the card ever leads to
    blocks that are already free. Linux frees them at the last close, and flushes
    the free-space map before the folder. After a cut between the two a new save
    got a deleted file's blocks, and a computer's disk check gave them back to
    the deleted one. Here the names are off the card first. A cut then costs
    free space at most."""
    held, last = [], None

    def release():
        try:
            if held:
                sync_volume(last)
        finally:
            while held:
                os.close(held.pop())

    try:
        for path in paths:
            try:
                held.append(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK))
                (path.rmdir if stat.S_ISDIR(os.fstat(held[-1]).st_mode) else path.unlink)()
                last = path.parent
            except OSError:
                if strict:
                    raise
            done()
            if len(held) >= 256:
                release()
    finally:
        if last is None:  # Nothing is deleted, so there is nothing to order.
            while held:
                os.close(held.pop())
        release()


def drop(path):
    """One reserved name, if a power cut left it."""
    if os.path.lexists(path):
        erase([regular(path)])


def held_room(data):
    """The space held back for saves (bird-room.h), in bytes."""
    path = data/ROOM
    return path.stat().st_size if path.is_file() and not path.is_symlink() else 0


def give_room(data, missing):
    """Give it up when it is all that is missing. An update leaves saves a margin
    of its own, and the file comes back by itself once there is plenty."""
    if not 0 < missing <= held_room(data):
        return False
    drop(data/ROOM)
    return True


def put_over(path, target):
    """Rename, with the old file's blocks held until its name is off the card."""
    old = os.open(target, os.O_RDONLY) if os.path.lexists(target) else None
    try:
        os.replace(path, target)
        sync_volume(target.parent)
    finally:
        if old is not None:
            os.close(old)


def fat_runs(fd):
    """Clusters in each piece of a file on FAT, in file order."""
    import fcntl
    info = os.fstat(fd)
    step = info.st_blksize // struct.unpack("i", fcntl.ioctl(fd, 2, bytes(4)))[0]  # FIGETBSZ
    runs, last = [], None
    for cluster in range(info.st_blocks*512 // info.st_blksize):
        block, = struct.unpack("i", fcntl.ioctl(fd, 1, struct.pack("i", cluster*step)))  # FIBMAP
        if block <= 0:
            raise OSError("unmapped cluster")
        if last is not None and block == last+step:
            runs[-1] += 1
        else:
            runs.append(1)
        last = block
    return runs


def best_start(runs, need):
    """(pieces, clusters to skip) of the least split place, taking free clusters in order."""
    best, end, total, skip = None, 0, 0, 0
    for start, length in enumerate(runs):
        while total < need and end < len(runs):
            total += runs[end]
            end += 1
        if total < need:
            break
        if best is None or end-start < best[0]:
            best = end-start, skip
        total -= length
        skip += length
    return best


def place(fd, size, gap):
    """Give an empty file on BIRD its clusters, in one piece when any hole fits.

    The loader reads a split kernel more slowly. FAT hands out free clusters in
    order, going round from the last one it gave, so holding those before a hole
    puts the file there. Nothing is written but the allocation table. Whatever
    fails, the file only stays split: it starts all the same.
    """
    if sys.platform != "linux":
        return
    import ctypes
    import fcntl
    libc = ctypes.CDLL(None, use_errno=True)

    def allocate(to, length):  # FALLOC_FL_KEEP_SIZE. A full volume gives what it has.
        libc.fallocate(to, 1, ctypes.c_long(0), ctypes.c_long(length))

    try:
        fcntl.ioctl(fd, FAT_ATTRIBUTES, bytes(4))
        cluster = os.fstat(fd).st_blksize
        allocate(fd, size)
        if len(fat_runs(fd)) <= 1:
            return
        os.ftruncate(fd, 0)
        room = os.fstatvfs(fd)
        with gap.open("xb") as hold:
            try:
                allocate(hold.fileno(), room.f_bavail*room.f_frsize)
                best = best_start(fat_runs(hold.fileno()), (size+cluster-1)//cluster)
                os.ftruncate(hold.fileno(), 0)
                if best and best[1]:
                    allocate(hold.fileno(), best[1]*cluster)
                allocate(fd, size)
            finally:
                gap.unlink()
    except OSError:
        os.ftruncate(fd, 0)


def free_runs(bitmap, count, after):
    """Free clusters in each piece, in the order exFAT gives them out once it
    gave out number after. The end of the card and its start are two pieces."""
    bits = bin(int.from_bytes(bitmap, "little") | 1 << len(bitmap)*8)[:2:-1][:count]
    return [len(run) for part in (bits[after+1:], bits[:after]) for run in part.split("1") if run]


def place_data(fd, size, gap):
    """The same for a large new file on BIRD-DATA. SYSTEM in many pieces costs
    time at every start (docs/SD_CARD.md, "A large file in many pieces").

    A save or a download may need room meanwhile. So the holes are read from the
    card's own map, only those before the chosen place are held, and with less
    than PLACE_ROOM left beside them nothing is. Whoever else writes at that
    moment can move the place. Then the file is split, as without this.
    """
    if sys.platform != "linux":
        return
    import fcntl
    try:
        info = os.fstat(fd)
        device = f"/sys/dev/block/{os.major(info.st_dev)}:{os.minor(info.st_dev)}/uevent"
        name = re.search(r"^DEVNAME=(.+)$", Path(device).read_text(), re.M)[1]
        drop(gap)
        try:
            # Through Linux's own memory of the card, so what is not written yet counts too.
            with open("/dev/"+name, "rb") as card, gap.open("xb", buffering=0) as hold:
                boot = card.read(512)
                heap, count, root = struct.unpack_from("<III", boot, 88)
                sector = 1 << boot[108]
                cluster = sector << boot[109]
                heap *= sector
                if boot[3:11] != b"EXFAT   ":
                    return
                hold.write(b"\0")  # Where Linux is now: it goes on from here.
                step, = struct.unpack("i", fcntl.ioctl(hold, 2, bytes(4)))  # FIGETBSZ
                block, = struct.unpack("i", fcntl.ioctl(hold, 1, bytes(4)))  # FIBMAP
                card.seek(heap + (root-2)*cluster)
                top = card.read(cluster)
                at = next(i for i in range(0, len(top), 32) if top[i] == 0x81)
                first, length = struct.unpack_from("<IQ", top, at+20)
                card.seek(heap + (first-2)*cluster)
                runs = free_runs(card.read(length), count, (block*step-heap)//cluster)
                best = best_start(runs, (size+cluster-1)//cluster)
                if not best or not best[1]:
                    return
                room = os.fstatvfs(fd)
                if room.f_bavail*room.f_frsize < size + best[1]*cluster + PLACE_ROOM:
                    return
                os.ftruncate(hold.fileno(), (1+best[1])*cluster)
                os.ftruncate(fd, size)
        finally:
            drop(gap)
    except (OSError, ValueError, TypeError, LookupError, StopIteration, struct.error):
        pass  # The caller gives the file its length.


def pieces(path):
    """For the report only. None where the volume cannot say."""
    try:
        with path.open("rb") as f:
            return len(fat_runs(f.fileno()))
    except OSError:
        return None


def kernel_pieces(boot):
    """Of the kernel that START reads, which is fastest in one piece."""
    return pieces(boot/(FAST if (boot/FAST).is_file() else "KERNEL"))


def drop_gap(root):
    # Left by a power cut, it would count as used space.
    drop(root/GAP)


def on_fat(path):
    """By the number statfs starts with. exFAT answers FAT's questions too since
    Linux 6, but refuses to exchange two files."""
    if sys.platform != "linux":
        return False
    import ctypes
    found = (ctypes.c_long*32)()
    return ctypes.CDLL(None).statfs(os.fsencode(path), found) == 0 and found[0] == 0x4d44


def exchange(one, other):
    """Swap two files' names, freeing nothing (RENAME_EXCHANGE)."""
    import ctypes
    call = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if call is None or call(-100, os.fsencode(one), -100, os.fsencode(other), 2) != 0:
        raise ValueError("this system can not replace a file safely")


def tidy(flash):
    """Drop what a power cut left on BIRD: the old file of an exchange, and lost
    blocks that the check at start-up kept as files."""
    # FAT also finds a file whose name differs in case. That one is not ours.
    exact_names(flash/"extlinux", SCRATCH)
    exact_names(flash/"bird-releases", SCRATCH, GAP)
    left = [flash/"extlinux"/SCRATCH, flash/"bird-releases"/SCRATCH, flash/"bird-releases"/GAP]
    left = [p for p in left if os.path.lexists(p)]
    left += [p for p in flash.iterdir() if re.fullmatch(r"FSCK\d{4}\.REC", p.name, re.I)]
    erase(regular(path) for path in left)
    tidy_themes(flash)


def tidy_themes(flash):
    """Drop every start archive with a theme but those the selectors name."""
    root, keep = flash/THEMES, set()
    if not os.path.lexists(root):
        return False
    require(root.is_dir() and not root.is_symlink(), "unexpected theme folder")
    for selector in (flash/SELECTOR, flash/SECOND):
        if selector != flash/SELECTOR and not os.path.lexists(selector):
            continue
        try:
            name = selected(selector)
            theme = plain_selector(selector)[1]
        except (OSError, ValueError):
            return False  # Unreadable: it may still name one of them.
        if theme:
            keep |= {root/name/f"{theme}.cpio.gz", root/name}
    gone = [p for p in sorted(root.rglob("*"), reverse=True) if p not in keep]  # Files before their folder.
    if not keep:
        gone.append(root)
    erase(gone)
    return bool(gone)


def ready(flash):
    """Before the first change to BIRD: tidy it, and see on two empty files that
    a file there can be exchanged. There is no second way to replace one."""
    require(os.access(flash/"bird-releases", os.W_OK), "boot staging directory is read-only")
    tidy(flash)
    one, other = flash/"bird-releases"/SCRATCH, flash/"bird-releases"/GAP
    try:
        one.touch()
        if on_fat(one):
            other.touch()
            exchange(one, other)
    finally:
        one.unlink(missing_ok=True)
        other.unlink(missing_ok=True)


def clear(folder):
    """Delete a folder. A cut can leave a file on exFAT without its name. Linux
    does not list it and does not delete what holds it: that goes out of the way."""
    if not os.path.lexists(folder):
        return
    erase([*(Path(top)/name for top, folders, files in os.walk(folder, topdown=False) for name in files + folders),
           folder], strict=False)
    if not os.path.lexists(folder):
        return
    home = next((p for p in folder.parents if p.name == "Bird"), None)
    if home is None or any(not p.is_dir() for p in folder.rglob("*")):
        shutil.rmtree(folder)  # Another reason: say it.
    os.rename(folder, next(p for p in (home/f".lost-{n}" for n in range(1, 1000)) if not os.path.lexists(p)))


def publish(source, target, expected, path):
    # A power cut can leave this reserved file. Never follow it or truncate
    # another inode. The stage and selector each own one scratch name.
    if not target.parent.exists():
        target.parent.mkdir(parents=True)
        sync_volume(target.parent)
    drop(path)
    temp = path.open("xb")
    try:
        with temp:
            with (regular(source).open("rb") if isinstance(source, Path) else source()) as f:
                require(not isinstance(source, Path) or os.fstat(f.fileno()).st_size == expected[0],
                        "source length changed")
                if target.name in PLACED or target.name.endswith(".cpio.gz"):
                    place(temp.fileno(), expected[0], path.with_name(GAP))
                elif not on_fat(path):  # Marked used on the card before anything fills them.
                    if target.name == SYSTEM:
                        place_data(temp.fileno(), expected[0], path.with_name(GAP))
                    temp.truncate(expected[0])
                    sync_volume(path.parent)
                shutil.copyfileobj(f, temp)
            temp.flush()
            os.fsync(temp.fileno())
        require(record(path) == expected, "failed staged readback")
        # The live selectors share a scratch file in extlinux. Check that
        # file against the tree now on the card, before either name changes.
        # A build's own copy is staged with its files and checked in validate.
        if (path.parent == target.parent and target.parent.name == "extlinux"
                and f"extlinux/{target.name}" in (SELECTOR, SECOND, SPARE_SELECTOR)):
            panel_on_card(target.parent.parent, regular(path).read_bytes())
        # Make the scratch allocation durable before moving it. Flush the
        # renamed file before reusing the same scratch entry for another file.
        sync_volume(path.parent)
        # A rename over a file on FAT frees the old one's clusters on the card
        # before the name points to the new ones. A cut between the two, then
        # the check at start-up, left the selector empty.
        exchanged = os.path.lexists(target) and on_fat(path)
        (exchange if exchanged else put_over)(path, target)
    except BaseException:
        drop(path)
        raise
    if exchanged:
        sync_volume(target.parent)
        erase([path])  # The old file.


def staging(dest):
    return dest.with_name("."+dest.name+".installing")


def exact_names(parent, *names):
    # A FAT lookup may also succeed through a case variant or an 8.3 alias.
    # Require a matching directory entry before claiming any existing path.
    folded = {name.casefold() for name in names}
    seen = set()
    for entry in parent.iterdir():
        if entry.name.rstrip(". ").casefold() in folded:
            require(entry.name in names and entry.name not in seen, "ambiguous managed path")
            seen.add(entry.name)
    for name in names:
        require(name in seen or not os.path.lexists(parent/name), "unexpected short-name alias")


def write_budget(root, files, names):
    # Never credit a sparse file's logical size or another hard link's blocks.
    payload = sum(files[k][0] for k in names)
    reclaim = 0
    if os.path.lexists(root/SCRATCH):
        info = regular(root/SCRATCH).stat()
        if info.st_nlink == 1:
            reclaim = min(payload, info.st_size, info.st_blocks*512)
    return payload + len(names)*PER_FILE - reclaim


def remaining(dest, files, *, details=False):
    require(all(k.split("/")[0].lower() != SCRATCH for k in files), "reserved name")
    partial = staging(dest)
    exact_names(dest.parent, dest.name, partial.name)
    complete = os.path.lexists(dest)
    if complete:
        require(not os.path.lexists(partial), "both staged and partial releases present")
        present = inventory(dest, managed=files)
        require(present == files, "release collision")
    else:
        present = inventory(partial, managed=files, interrupted=True) if os.path.lexists(partial) else {}
        # On FAT a cut just after a rename can leave the new name with no
        # contents yet. stage() writes it again.
        present = {k: v for k, v in present.items() if v[0] or not files.get(k, v)[0]}
        require(all(files.get(k) == v for k, v in present.items()), "unexpected partial file")
    missing = files.keys() - present.keys()
    needed = write_budget(partial, files, missing) if not complete else 0
    if details:
        return dict(complete=complete, files_to_copy=len(missing), payload_bytes=sum(files[k][0] for k in missing),
                    staging_bytes=needed)
    return needed


def reserve(parent, key, needed, charged, capacity, operation):
    if not needed:
        return
    # Directory rehearsals (unlike the two physical volumes) may share a disk.
    device = parent.stat().st_dev
    charged[device] = charged.get(device, 0) + needed
    free = capacity(parent)
    require(free >= charged[device], f"insufficient {key} {operation} capacity: "
            f"need {charged[device]} bytes on filesystem, {free} free")
    require(os.access(parent, os.W_OK), f"{key} {operation} directory is read-only")


def check_selector_scratch(flash):
    directory = flash/"extlinux"
    exact_names(directory, SCRATCH, Path(SELECTOR).name, Path(SECOND).name)
    if os.path.lexists(directory/SCRATCH):
        regular(directory/SCRATCH)
    require(os.access(directory, os.W_OK), "selector directory is read-only")


def prepare(flash, data, meta, active, capacity):
    old, new = meta["base"], meta["target"]
    report = dict(active=active["release"], target=new["release"], options=new["options"])
    if active == new:
        return dict(report, action="already-active")
    require(active == old, "wrong installed base")
    check_selector_scratch(flash)
    boot, runtime = paths(flash, data, new["release"])
    charged = {}
    for dest, key in ((runtime, "runtime"), (boot, "boot")):
        tree = remaining(dest, new[key], details=True)
        # An already-published DATA tree only needs verification and a flush.
        margin = MARGIN if key == "boot" or not tree["complete"] else 0
        tree["required_bytes"] = tree["staging_bytes"] + margin
        reserve(dest.parent, key, tree["required_bytes"], charged, capacity, "staging")
        report[key] = tree
    return dict(report, action="install")


def preflight(flash, data, bundle, public, *, plan=None, capacity=lambda path: shutil.disk_usage(path).free):
    """Read-only snapshot. Install always checks the actual card and bundle again."""
    meta = verify(bundle, public, plan=plan)
    return prepare(flash, data, meta, current(flash, data), capacity)


def stage(source, dest, files, checkpoint):
    # Each release ID is immutable. A restart may reuse only identical files.
    if dest.exists():
        require(inventory(dest, managed=files) == files, "release collision")
        sync_volume(dest.parent)
        return
    partial = staging(dest)
    partial.mkdir(exist_ok=True)
    sync_volume(partial.parent)
    drop(partial/SCRATCH)
    drop_gap(partial)
    for name in laid(files):
        path = partial/name
        if not path.exists() or files[name][0] and not path.stat().st_size:
            publish(source/name, path, files[name], partial/SCRATCH)
            checkpoint("file")
    require(inventory(partial, managed=files) == files, "incomplete stage")
    sync_volume(partial)
    os.rename(partial, dest)
    sync_volume(dest.parent)


def identity(path):
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def retirement_files(root, files, *, content=True):
    exact_names(root.parent, root.name)
    if not os.path.lexists(root):
        return None
    present = {}
    directories = {root.parent, root}
    for name, path in inventory_paths(root, managed=files, deleting=not content):
        directories.add(path.parent)
        present[name] = identity(path)
        # A cut while deleting, then the check at start-up, leaves files short,
        # and some without their long name.
        require(name in files and (record(path) == files[name] if content else path.stat().st_size <= files[name][0])
                or not content and name not in files and half_deleted(name, files), "changed retirement candidate")
    require(all(os.access(p, os.W_OK | os.X_OK) for p in directories),
            "retirement directory is read-only")
    return present


def retire(root, present, checkpoint, files):
    if present is None:
        return
    require(root.is_dir() and not root.is_symlink(), "changed retirement tree")

    def verified():
        for name, original in present.items():
            # Catch a replaced/edited entry between verification of both volumes
            # and its unlink. Not a substitute for exclusive card access (FAT times
            # can be coarse). No second read of the entire retiring SYSTEM.
            require(identity(root/name) == original, "retirement candidate changed after verification")
            yield root/name
    erase(verified(), lambda: checkpoint("cleanup"))
    allowed = owned_directories(files)
    for directory in sorted(root.rglob("*"), reverse=True):
        name = directory.relative_to(root).as_posix()
        require(name in allowed or half_deleted(name, allowed), "changed retirement directory")
    clear(root)  # Only empty folders are left.
    sync_volume(root.parent)


def install(flash, data, bundle, public, *, accept=False, plan=None, checkpoint=lambda step: None,
            capacity=lambda path: shutil.disk_usage(path).free):
    meta = verify(bundle, public, plan=plan)
    old, new = meta["base"], meta["target"]
    active = current(flash, data)
    if active == new:
        # A retry may still see cached bytes after a failed final flush.
        sync_volume(data)
        sync_volume(flash)
    if accept:
        require(active == new, "new release not active")
        tidy(flash)
        # Check both filesystems before dismantling either half of the base.
        roots = paths(flash, data, old["release"])
        candidates = [(root, retirement_files(root, old[key]), old[key])
                      for root, key in zip(roots, ("boot", "runtime"))]
        for root, present, files in candidates:
            retire(root, present, checkpoint, files)
        return
    if active == new:
        return
    ready(flash)
    prepare(flash, data, meta, active, capacity)
    boot, runtime = paths(flash, data, new["release"])
    checkpoint("preflight")
    stage(bundle/"runtime", runtime, new["runtime"], checkpoint)
    checkpoint("runtime")
    stage(bundle/"boot", boot, new["boot"], checkpoint)
    checkpoint("boot")
    require(validate(boot, runtime) == new and current(flash, data) == old, "stage or base changed")
    checkpoint("verified")
    check_selector_scratch(flash)
    publish(boot/SELECTOR, flash/SELECTOR, new["boot"][SELECTOR], flash/"extlinux"/SCRATCH)
    checkpoint("activated")
    require(current(flash, data) == new, "activation failed")


def revert(flash, data, bundle, public):
    """Reader only. Undo this exact activation before acceptance, without deleting either OS."""
    check_layout(flash, data)
    meta = signed_transition(bundle, public)
    base, target = meta["base"], meta["target"]
    boot, runtime = paths(flash, data, base["release"])
    require(validate(boot, runtime) == base, "damaged recovery base")
    selector = flash/SELECTOR
    active = record(selector)
    if active == base["boot"][SELECTOR]:
        sync_volume(flash)
        return
    require(active == target["boot"][SELECTOR], "expected signed target selector")
    check_selector_scratch(flash)
    ready(flash)
    publish(boot/SELECTOR, selector, base["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == base, "reversion failed")


def check_restore_target(flash, data, target):
    """Identify the installed variant even when the kernel or SYSTEM is damaged."""
    check_layout(flash, data)
    boot, runtime = paths(flash, data, target["release"])
    for root in (boot, runtime):
        exact_names(root.parent, root.name)
    require(boot.is_dir() and not boot.is_symlink(), "missing installed boot tree")
    # A release name alone can match a different USB profile or provider set.
    require(any(os.path.lexists(boot/name) and record(boot/name) == target["boot"][name]
                for name in ("deploy-manifest.tsv", ".complete")), "wrong installed manifest")
    # Two valid provider selections can have byte-identical boot trees.
    # A missing/torn plan can be recovered from the operator's signed receipt,
    # but a surviving different selection is not a request to reconfigure.
    if os.path.lexists(runtime):
        require(runtime.is_dir() and not runtime.is_symlink(), "unsafe runtime tree")
        path = runtime/"components.json"
        if os.path.lexists(path):
            require(regular(path).stat().st_size <= 1 << 20, "oversized installed selection")
            try:
                plan = json.loads(path.read_bytes())
            except ValueError:
                plan = None
            if isinstance(plan, dict) and {"release", "options"} <= plan.keys():
                require(plan["release"] == target["release"] and plan["options"] == target["options"],
                        "different installed component selection")
    selector = flash/SELECTOR
    if os.path.lexists(selector):
        require(b"dev-current" not in regular(selector).read_bytes().lower(), "development selector")
        try:
            active = selected(selector)
        except (ValueError, UnicodeError):
            active = None
        require(active in (None, target["release"]), "another release selected")
    return boot, runtime


def restore(flash, data, bundle, public, release, *, capacity=lambda path: shutil.disk_usage(path).free):
    """Exclusive reader only. Restore this same signed OS after file damage."""
    target = verify(bundle, public)["target"]
    require(release == target["release"], "specify the signed target")
    boot, runtime = check_restore_target(flash, data, target)
    selector = flash/SELECTOR
    fix_selector = not os.path.lexists(selector) or record(selector) != target["boot"][SELECTOR]
    if fix_selector:
        check_selector_scratch(flash)
    plans = []
    charged = {}
    for root, key in ((runtime, "runtime"), (boot, "boot")):
        files = target[key]
        present = inventory(root, managed=files, interrupted=True) if os.path.lexists(root) else {}
        require(not any(name.split("/")[0].lower() == SCRATCH for name in files)
                and present.keys() <= files.keys(),
                "unexpected installed file")
        changes = [name for name in files if present.get(name) != files[name]]
        if changes or (key == "boot" and fix_selector):
            needed = write_budget(root, files, changes) + MARGIN
            reserve(root.parent, key, needed, charged, capacity, "restoration")
        plans.append((root, key, changes, os.path.lexists(root/SCRATCH)))

    ready(flash)
    for root, key, changes, interrupted in plans:
        if interrupted:
            drop(root/SCRATCH)
        for name in laid(changes):
            publish(bundle/key/name, root/name, target[key][name], root/SCRATCH)
        sync_volume(root)
    # The selector is last, even when the only surviving copy was torn.
    repair(flash, data, bundle, public, release)
    require(current(flash, data) == target, "restoration failed")


def repair(flash, data, bundle, public, release):
    """External A repair only. No release inference, fallback or dev recovery."""
    check_layout(flash, data)
    meta = signed_transition(bundle, public)
    choices = [meta[k] for k in ("base", "target") if meta[k]["release"] == release]
    require(len(choices) == 1, "specify one signed release")
    expected = choices[0]
    boot, runtime = paths(flash, data, release)
    require(validate(boot, runtime) == expected, "damaged repair candidate")
    selector = flash/SELECTOR
    if os.path.lexists(selector):
        original = regular(selector).read_bytes()
        require(b"dev-current" not in original.lower(), "development selector")
        try:
            name = selected(selector)
        except (ValueError, UnicodeError):
            name = None
        if name is not None:
            existing, _ = paths(flash, data, name)
            require(not existing.is_symlink(), "unsafe selector")
            candidate = existing/SELECTOR
            if candidate.exists() and regular(candidate).read_bytes() == original:
                require(name == release, "refusing to switch an intact selector")
                sync_volume(flash)
                return
    check_selector_scratch(flash)
    ready(flash)
    publish(boot/SELECTOR, selector, expected["boot"][SELECTOR], selector.parent/SCRATCH)
    require(current(flash, data) == expected, "selector repair failed")


# One build, one bundle (docs/ONE_BUILD_UPDATE.md). A signed description of
# one build replaces the signed old-and-new pair: whatever the card ran, the
# same bundle installs, updates to and repairs this build. The card keeps the
# installed build's description beside its runtime tree, and an install first
# checks the installed files against it, so an unknown card is never a base.
BUILD_SCHEMA = "bird-build-v1"
BUILD_MEMBERS = ("build.json", "build.sig")


def boot_room(files):
    """What a build may take on BIRD: every file as staging counts it, and once
    more its start archive with an added theme."""
    archive = files["bird-initramfs.cpio.gz"][0] + THEME_GROWTH
    return sum(size + PER_FILE for size, _ in files.values()) + archive + PER_FILE


def build_contract():
    return {k: v for k, v in CONTRACT.items() if k != "bootloader"}


def described(root, release):
    """The stored description's two files for an installed build."""
    return [root/"Bird/runtime"/f"{release_id(release)}.{name}" for name in BUILD_MEMBERS]


def sign_build(bundle, key, number, follows, packs=None, extras=()):
    require(type(number) is int and type(follows) is int and 0 <= follows <= number,
            "build numbers must satisfy 0 <= follows <= build")
    require({p.name for p in bundle.iterdir()} == {"boot", "runtime"}, "unexpected bundle member")
    target = validate(bundle/"boot", bundle/"runtime", pinned=False, needs=packs)
    for tree in ("boot", "runtime"):
        names = {name for name, _ in inventory_paths(bundle/tree, managed=target[tree])}
        require(names == target[tree].keys(), "bundle changed before signing")
    if START in target["boot"]:
        asked, = struct.unpack_from("<I", (bundle/"boot"/START).read_bytes(), 8)
        require(asked in START_SINCE and follows >= START_SINCE[asked],
                f"earlier updaters refuse this START: the build has to follow {START_SINCE.get(asked)}")
    require(FAST not in target["boot"] or follows >= FAST_SINCE,
            f"earlier updaters refuse a second kernel: the build has to follow {FAST_SINCE}")
    # No released updater can match a framed FAST to its late part.
    if FAST in target["boot"]:
        with (bundle/"boot"/FAST).open("rb") as src:
            require(src.read(16) != FRAMED, "earlier updaters refuse a framed FAST")
    if extras:
        require(set(extras) <= set(target.get("packs", {})), "an extra is not a part of this build")
        target = dict(target, extras=sorted(extras))
    # What bird-rescue.c has room for. Its own build must be one it can repair.
    require(len(target["boot"]) + len(target["runtime"]) <= 1024 and len(target.get("packs", {})) <= 128,
            "too many files or parts for the repair with L2+R2")
    room = boot_room(target["boot"])
    require(room <= BOOT_ROOM, f"the start files need {-(-room >> 20)} MB of BIRD, a build may take "
                               f"{BOOT_ROOM >> 20}: no card could hold it beside the build before")
    contract = build_contract()
    # bird-rescue.c looks for these two side by side, before the first closing brace.
    card = encode({k: contract[k] for k in ("layout", "model")})[1:-1]
    text = encode(contract)
    require(card in text and text.index(b"}") == len(text)-1, "the repair with L2+R2 can't read this contract")
    body = encode(dict(target, schema=BUILD_SCHEMA, contract=contract, build=number,
                       follows=follows, loaders=sorted(LOADERS)))
    signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key], input=body)
    trusted = bundle/"boot/update/trust.pubs"
    if "update/trust.pubs" in target["boot"]:
        # The next update checks this build with this build's own keys. Without the
        # one that signs it, it would install, stay, and never take another update.
        require(len(public_keys(trusted)) <= 3, "a build trusts at most three keys")
        try:
            check_signature(body, signature, trusted)
        except ValueError:
            raise ValueError("this build doesn't trust the key that signs it: keep that key as its third") from None
    for name, buf in zip(BUILD_MEMBERS, (body, signature)):
        with (bundle/name).open("xb") as f:
            f.write(buf)


def public_keys(public):
    """[(bytes, modulus)] of a file holding one to six PEM public keys: the
    release key, the offline spare and, for one update, a key being retired.
    Twice that where two builds' keys count (handheld.Card.both_keys)."""
    keys = []
    try:
        text = regular(public).read_text()
        block = r"-----BEGIN PUBLIC KEY-----\n([A-Za-z0-9+/=\n]+?)-----END PUBLIC KEY-----\n?"
        require(not re.sub(block, "", text).strip(), "")
        for body in re.findall(block, text):
            der = base64.b64decode(body.replace("\n", ""), validate=True)
            size = next(n for n in (256, 384, 512) if len(der) == n + 38)
            # The one DER form of an RSA key this long with exponent 65537.
            head = bytes.fromhex("30820000300d06092a864886f70d01010105000382000000308200000282000000")
            for at, length in ((2, size+34), (21, size+15), (26, size+10), (30, size+1)):
                head = head[:at] + length.to_bytes(2, "big") + head[at+2:]
            require(der[:33] == head and der[-5:] == bytes.fromhex("0203010001") and der[33] & 0x80, "")
            keys.append((size, int.from_bytes(der[33:-5], "big")))
        require(1 <= len(keys) <= 6 and len(set(keys)) == len(keys), "")
    except (ValueError, IndexError, StopIteration):
        raise ValueError("expected one to six different RSA public keys of 2048, 3072 or 4096 bits, "
                         "exponent 65537") from None
    return keys


def check_signature(body, signature, public):
    """RSA PKCS#1 v1.5 with SHA-256, as openssl signs and bird-rescue checks,
    by any one of the trusted keys. Handhelds have Python and no openssl command."""
    value = int.from_bytes(signature, "big")
    digest = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(body).digest()
    require(any(len(signature) == size and value < modulus and pow(value, 65537, modulus).to_bytes(size, "big")
                == b"\0\1" + b"\xff"*(size-3-len(digest)) + b"\0" + digest
                for size, modulus in public_keys(public)), "signature verification failed")


def read_description(body_path, sig_path, public):
    for path, limit in ((body_path, 1 << 20), (sig_path, 8192)):
        require(0 < regular(path).stat().st_size <= limit, "invalid build description size")
    body = body_path.read_bytes()
    check_signature(body, sig_path.read_bytes(), public)
    desc = json.loads(body)
    # The signature vouches for the rest. This also reads builds that came before
    # and after this one, to go back to one or to delete it, so another kernel or
    # a word it does not know is no reason to refuse (docs/ONE_BUILD_UPDATE.md).
    require(isinstance(desc, dict) and body == encode(desc) and desc.keys() >=
            {"schema", "contract", "release", "build", "follows", "loaders", "boot", "runtime", "options"}
            and desc["schema"] == BUILD_SCHEMA and isinstance(desc["contract"], dict)
            and all(desc["contract"].get(k) == CONTRACT[k] for k in ("model", "soc", "layout"))
            and type(desc["build"]) is int and type(desc["follows"]) is int
            and 0 <= desc["follows"] <= desc["build"]
            and isinstance(desc["loaders"], list) and isinstance(desc["options"], list),
            "incompatible build description")
    release_id(desc["release"])
    for key in ("boot", "runtime"):
        files = desc[key]
        require(isinstance(files, dict) and all(
            isinstance(v, list) and len(v) == 2 and type(v[0]) is int and v[0] >= 0
            and isinstance(v[1], str) and re.fullmatch("[0-9a-f]{64}", v[1])
            for v in files.values()), "invalid signed inventory")
    if "packs" in desc:
        check_needs(desc["packs"])
        require({SYSTEM, *map(pack_file, desc["packs"])} <= set(desc["runtime"]), "invalid pack list")
    extras = desc.get("extras", [])
    require(isinstance(extras, list) and all(name in desc.get("packs", {}) for name in extras), "invalid pack list")
    return desc


def admit(desc, loader):
    """A build goes only onto a card whose loader it was signed for. Builds
    already on the card are not asked: they started there, and going back to
    one or deleting it must stay possible after the loader changed."""
    require(loader in desc["loaders"], "build not signed for this card's loader")


def tree_of(desc):
    return {k: desc[k] for k in ("release", "boot", "runtime", "options", "packs") if k in desc}


def verify_build(bundle, public, loader=None):
    """For the card's loader, or the one new cards get."""
    require({p.name for p in bundle.iterdir()} == {"boot", "runtime", *BUILD_MEMBERS},
            "unexpected bundle member")
    desc = read_description(*(bundle/n for n in BUILD_MEMBERS), public)
    admit(desc, loader or LOADER)
    require(validate(bundle/"boot", bundle/"runtime", expected=desc, pinned=False) == tree_of(desc),
            "altered bundle")
    return desc


def intact(desc, boot, runtime):
    """Every byte is the signed one, and nothing else is there. What a build has
    to look like inside was checked when it was signed. Asking that again here
    would hold every other build to this one's rules."""
    held = inventory(runtime, managed=desc["runtime"])
    parts = {name for name in desc.get("packs", {}) if pack_file(name) in held}
    return inventory(boot, managed=desc["boot"]) == desc["boot"] and held == with_packs(desc, parts)


def installed_build(flash, data, public, release=None):
    """The selected (or named) build, only if its files match its signed description."""
    check_layout(flash, data)
    name = selected(flash/SELECTOR) if release is None else release
    body, sig = described(data, name)
    require(os.path.lexists(body) and os.path.lexists(sig),
            "installed build has no signed description: repair it with a reader first")
    desc = read_description(body, sig, public)
    require(desc["release"] == name, "description names another build")
    boot, runtime = paths(flash, data, name)
    try:
        whole = intact(desc, boot, runtime)
    except (OSError, ValueError):
        whole = False
    require(whole, "installed files differ from their signed description: repair the build first")
    if release is None:
        plain, theme = plain_selector(flash/SELECTOR)
        require((boot/start_file(flash)).read_bytes() == plain
                and (theme is None or (flash/THEMES/name/f"{theme}.cpio.gz").is_file()), "damaged selector")
    return desc


def stored_builds(data):
    names = set()
    for entry in (data/"Bird/runtime").iterdir():
        for suffix in ("."+BUILD_MEMBERS[0], "."+BUILD_MEMBERS[1]):
            if entry.name.endswith(suffix):
                names.add(entry.name[:-len(suffix)])
    return sorted(names)


def publish_description(bundle, data, desc):
    for source, target in zip((bundle/n for n in BUILD_MEMBERS), described(data, desc["release"])):
        expected = record(source)
        if not (os.path.lexists(target) and record(target) == expected):
            publish(source, target, expected, target.parent/SCRATCH)


# Which kernel a build starts, the clock chip's fourth word: what a second try writes over each state.
WHOLE_TRY = {0x00: 0x50, 0x01: 0x50, 0x50: 0x50, 0x30: 0x51, 0x31: 0x51, 0x51: 0x51}


def form_name(release):
    """The build's name in that word: FNV-1a without its lowest byte."""
    name = 0x811c9dc5
    for byte in release.encode():
        name = (name ^ byte) * 0x01000193 & 0xffffffff
    return name & ~0xff


class Word:
    """The RTC word. Read and written whole, as the loader and Linux do."""
    AT, OFFSET, FORM = 0x07000000, 0x11c, 0x10c

    def __init__(self, path="/dev/mem"):
        self.path = path

    def access(self, value=None, offset=OFFSET):
        import ctypes
        import mmap
        fd = os.open(self.path, os.O_RDWR | os.O_SYNC)
        try:
            page = mmap.mmap(fd, 4096, offset=self.AT)
        finally:
            os.close(fd)
        word = ctypes.c_uint32.from_buffer(page, offset)
        if value is not None:
            word.value = value
        value = word.value
        del word
        page.close()
        return value

    def get(self):
        return self.access()

    def set(self, value):
        require(self.access(value) == value, "the clock chip did not keep the word")

    def try_whole(self, release):
        """Before a second try of a build: its first start takes the whole kernel, not the fast
        one. A handheld that is on the whole one already needs no word (kernel/bird-boot/README.md)."""
        if (state := WHOLE_TRY.get(self.access(offset=self.FORM) & 0xff)) is not None:
            word = form_name(release) | state
            require(self.access(word, self.FORM) == word, "the clock chip did not keep the word")

    def stop_watchdog(self, path="/dev/watchdog"):
        """The kernel kept the loader's watchdog running for this try."""
        with open(path, "wb", buffering=0) as dog:
            dog.write(b"V")


BOARD = Path("/proc/device-tree/compatible")


def on_handheld():
    """By the board's name. These steps also run on a computer with the card in a
    reader, whose memory at that address is its own."""
    try:
        return b"anbernic,rg34xx-sp" in BOARD.read_bytes().split(b"\0")
    except OSError:
        return False


def disarm():
    """Take back a try that is asked for, before the two selectors are made the same.
    The next start would count as that try, and nothing would end it."""
    if not on_handheld():
        return
    word = Word()
    if word.get():
        word.set(0)


def mirror(flash):
    """Make the second selector say what the selector says, if the card has one.
    One that names no build is left alone: the other may be the only whole one."""
    selector, second = flash/SELECTOR, flash/SECOND
    if not os.path.lexists(second):
        return
    try:
        selected(selector)
    except (OSError, ValueError):
        return
    expected = record(selector)
    if record(second) != expected:
        disarm()
        publish(selector, second, expected, flash/"extlinux"/SCRATCH)


def switch(flash, source, expected):
    """Start this from now on. With a second selector, it names what the card
    starts now before the first is touched, and the new one only after: a cut in
    between never leaves the loader only a build that nobody has started."""
    mirror(flash)
    publish(source, flash/SELECTOR, expected, flash/"extlinux"/SCRATCH)
    mirror(flash)


def pending(flash):
    """An update waits for its one try, or had it and did not say that it runs."""
    second = flash/SECOND
    try:
        return os.path.lexists(second) and selected(second) != selected(flash/SELECTOR)
    except (OSError, ValueError):
        return False


def spare_text(flash, running=None):
    """The selector of the build it names, if that one can be a spare: with a
    START of its own that says when it runs. `running` asks that it is this one."""
    selector = flash/SELECTOR
    try:
        text = plain_selector(selector)[0]  # Its theme's archive is not kept.
        release = selected(selector)
    except (OSError, ValueError):
        return None
    good = {START_WORD, b"bird.unfinished=1"} <= set(text.split()) and running in (None, release)
    return text if good else None


SPARE_WORD = b"bird.spare=1"  # Only in spare.conf: Linux then knows that the loader started it.


def keep_spare(flash, running=None):
    """Before the selector names another build: the one it names now has run, so
    the locked loader may start it if the other's START is ever bad."""
    if (text := spare_text(flash, running)) is None:
        return
    if SPARE_WORD not in text.split():
        text = re.sub(rb"(?mi)^(\s*APPEND\b[^\r\n]*)", rb"\1 " + SPARE_WORD, text)
    scratch = flash/"extlinux"/SCRATCH
    try:
        publish(lambda: io.BytesIO(text), flash/SPARE_SELECTOR, [len(text), hashlib.sha256(text).hexdigest()], scratch)
        sync_volume(flash)
    except OSError as error:  # No room. A good new build is not given up for want of a spare.
        print(f"bird update: no spare: {error}", flush=True)


def drop_spare(flash):
    """Before any build is deleted, which the spare may name."""
    spare = flash/SPARE_SELECTOR
    if os.path.lexists(spare):
        erase([regular(spare)])
        sync_volume(flash)


def spare_for_going_back(flash, running):
    """The spare names the build that is about to be selected, which is no spare.
    The one that runs now takes its place, if the selector names it: after an
    install that nobody has started it doesn't. Nothing here stops the going back."""
    try:
        drop_spare(flash)
    except (OSError, ValueError) as error:
        print(f"bird update: the old spare stays: {error}", flush=True)
        return
    if running and os.path.lexists(flash/SECOND):  # Only a loader with the fallback reads one.
        keep_spare(flash, running)


def stay_on(flash, data, release):
    """The loader started its spare, because the chosen build didn't start: the
    spare is the chosen one from now on. As in promote(), nothing is read over:
    it runs. A cut anywhere leaves a build that has run, named by the selector
    or by the spare, which goes last."""
    desc = json.loads(described(data, release)[0].read_bytes())
    boot, _ = paths(flash, data, release)
    start = fits_screen(flash, desc)
    check_selector_scratch(flash)
    ready(flash)
    forget_adopted(data)
    switch(flash, boot/start, desc["boot"][start])
    drop_spare(flash)


def forget_adopted(data):
    """Builds before the shared save folders write elsewhere. After any switch
    the next start looks once whether they left newer saves (bird-adopt.h)."""
    marker = data/"Bird/state/saves-p2"
    if os.path.lexists(marker):
        marker.unlink()
        sync_volume(marker.parent)


def select_build(flash, data, desc, public):
    boot, _ = paths(flash, data, desc["release"])
    start = fits_screen(flash, desc)
    check_selector_scratch(flash)
    ready(flash)
    forget_adopted(data)
    switch(flash, boot/start, desc["boot"][start])
    require(installed_build(flash, data, public) == desc, "activation failed")


def try_build(flash, data, desc, arm):
    """An update on a loader with the fallback: the selector keeps the running
    build, the second one names the new build, and `arm` asks for its one try."""
    boot, _ = paths(flash, data, desc["release"])
    start = fits_screen(flash, desc)
    check_selector_scratch(flash)
    ready(flash)
    forget_adopted(data)
    publish(boot/start, flash/SECOND, desc["boot"][start], flash/"extlinux"/SCRATCH)
    sync_volume(flash)
    require(record(flash/SECOND) == desc["boot"][start], "activation failed")
    arm()


def promote(flash, data, release):
    """The new build runs: the selector gets what the second one says. Its files
    were checked before the try, and reading them all again would hold the menu."""
    second = flash/SECOND
    require(selected(second) == release, "the second selector names another build")
    check_selector_scratch(flash)
    ready(flash)
    keep_spare(flash)
    publish(second, flash/SELECTOR, record(second), flash/"extlinux"/SCRATCH)


def install_build(flash, data, bundle, public, *, loader=None, add=(), checkpoint=lambda step: None,
                  capacity=lambda path: shutil.disk_usage(path).free, arm=None, skip=False):
    """`skip`, only over USB, passes over the builds in between: what a build may follow is
    what the updater on the card can check, and over USB the new build's own does it. `arm`, only with a loader of FALLBACK_LOADERS, asks it for one try of the
    new build and leaves the selector (try_build). `add` names new parts that the person said yes to. The rest get a -name
    line like every part that is left out, so no one is asked again."""
    target = verify_build(bundle, public, loader)
    active = installed_build(flash, data, public)
    fits_screen(flash, target)
    boot, runtime = paths(flash, data, target["release"])
    wanted = wanted_packs(data, target, paths(flash, data, active["release"])[1], active, add)
    held = present_packs(target, runtime)
    missing = sorted(map(pack_file, wanted - held))
    require(all(os.path.lexists(bundle/"runtime"/name) for name in missing), "update lacks a chosen part")
    files = with_packs(target, held | wanted)
    # Before the new build is selected. The one running ignores extra lines.
    note = (lambda: note_choices(data, target, wanted)) if "packs" in target else (lambda: None)
    if active == target:
        tidy(flash)
        note()
        add_packs(bundle, runtime, target, missing, capacity, checkpoint)
        publish_description(bundle, data, target)
        sync_volume(data)
        sync_volume(flash)
        return dict(action="already-active", release=target["release"])
    require(active["release"].lower() != target["release"].lower(), "release ID reused")
    require(target["build"] > active["build"], "older build: switch back instead")
    require(skip or active["build"] >= target["follows"], "build skipped: install the intermediate build first")
    others = [n for n in stored_builds(data) if n not in (active["release"], target["release"])]
    require(not others, "accept or switch back the previous update first")
    check_selector_scratch(flash)
    ready(flash)
    if runtime.exists():  # Gone back from this build earlier: it may lack a part now chosen.
        add_packs(bundle, runtime, target, missing, capacity, checkpoint)
    else:  # A cut may have staged a part that is no longer wanted.
        for name in target.get("packs", {}):
            if name not in wanted:
                drop(staging(runtime)/pack_file(name))
    drop_gap(staging(boot))
    charged = {}
    for dest, key, listed in ((runtime, "runtime", files), (boot, "boot", target["boot"])):
        tree = remaining(dest, listed, details=True)
        margin = MARGIN if key == "boot" or not tree["complete"] else 0
        reserve(dest.parent, key, tree["staging_bytes"] + margin, charged, capacity, "staging")
    checkpoint("preflight")
    note()
    stage(bundle/"runtime", runtime, files, checkpoint)
    checkpoint("runtime")
    stage(bundle/"boot", boot, target["boot"], checkpoint)
    checkpoint("boot")
    publish_description(bundle, data, target)
    checkpoint("described")
    require(installed_build(flash, data, public, target["release"]) == target and
            installed_build(flash, data, public) == active, "stage or base changed")
    checkpoint("verified")
    if arm:
        try_build(flash, data, target, arm)
    else:
        select_build(flash, data, target, public)
    checkpoint("activated")
    return dict(action="installed", release=target["release"], previous=active["release"],
                kernel_pieces=kernel_pieces(boot),
                system_pieces=pieces(runtime/SYSTEM))


def add_packs(bundle, runtime, target, names, capacity, checkpoint):
    """Put signed packs into an installed build's folder, one rename each."""
    if not names:
        return
    reserve(runtime.parent, "runtime", sum(target["runtime"][n][0]+PER_FILE for n in names) + MARGIN,
            {}, capacity, "staging")
    for name in names:
        publish(bundle/"runtime"/name, runtime/name, target["runtime"][name], runtime.parent/SCRATCH)
        checkpoint("file")


class Waiting(ValueError):
    """The build before this one is still on the card, until Keep."""


class Returned(ValueError):
    """The card went back, and the newer build is still on it."""


def only_build(data, desc):
    """A part comes and goes while its build is alone. The other one would keep
    its copy, and the space would never come back."""
    others = [n for n in stored_builds(data) if n != desc["release"]]
    for name in others:
        try:
            older = json.loads(described(data, name)[0].read_bytes())["build"] < desc["build"]
        except (OSError, ValueError, KeyError):
            older = False  # A cut while it was deleted: nothing goes back to it.
        if older:
            raise Waiting("keep the update first, or go back")
    if others:
        raise Returned("another version is still on the card")


def may_add(data, desc, names):
    """only_build(), but for adding what no other stored build has a part for,
    while the older one waits for Keep. Such a part can't differ between the two:
    going back, the old build knows neither its file nor its line, and the way
    back stays (tools/parts-model)."""
    try:
        only_build(data, desc)
    except Waiting:
        needs = desc.get("packs", {})
        new = set(names) | closure(needs, names) - present_packs(desc, data/"Bird/runtime"/desc["release"])
        for name in stored_builds(data):
            if name != desc["release"]:
                other = json.loads(described(data, name)[0].read_bytes())
                if new & set(other.get("packs", {})):
                    raise


def delete_part(data, desc, name, detached, *, checkpoint=lambda step: None):
    """Delete a part of the running build, those that can't run without it, and
    RetroArch with its last emulator. Also what a cut left of an earlier one.
    `detached(names)` holds them unmounted meanwhile, or refuses."""
    needs, runtime = desc.get("packs", {}), data/"Bird/runtime"/desc["release"]
    require(name in needs and name not in AUTOMATIC, "not a part of this build")
    only_build(data, desc)
    gone = {n for n in needs if name in closure(needs, [n])}
    wanted = closure(needs, wanted_packs(data, desc, runtime) - gone - AUTOMATIC)
    # What needs another part goes first, so none is ever there without it.
    doomed = sorted(present_packs(desc, runtime) - wanted, key=lambda n: (-len(closure(needs, [n])), n))
    with detached(doomed):
        # The choice first: after a cut nothing brings the part back.
        note_choices(data, desc, wanted)
        checkpoint("choice")
        for n in doomed:
            erase([regular(runtime/pack_file(n))])
            checkpoint("file")
    return doomed


def add_parts(data, desc, names, source, *, checkpoint=lambda step: None,
              capacity=lambda path: shutil.disk_usage(path).free):
    """Put parts into the running build, each with what it needs, and choose them.
    `source(file)` opens the bytes. Only the ones in the signed list are taken."""
    needs, runtime = desc.get("packs", {}), data/"Bird/runtime"/desc["release"]
    require(all(n in needs for n in names), "not a part of this build")
    may_add(data, desc, names)
    missing = sorted(closure(needs, names) - present_packs(desc, runtime),
                     key=lambda n: (len(closure(needs, [n])), n))
    rows = {n: desc["runtime"][pack_file(n)] for n in missing}
    reserve(runtime.parent, "runtime", sum(size + PER_FILE for size, _ in rows.values()) + MARGIN,
            {}, capacity, "staging")
    for n, row in rows.items():
        publish(lambda: source(pack_file(n)), runtime/pack_file(n), row, runtime.parent/SCRATCH)
        checkpoint("file")
    note_choices(data, desc, closure(needs, wanted_packs(data, desc, runtime) | set(names)))
    checkpoint("choice")
    return missing


def accept_build(flash, data, public, *, checkpoint=lambda step: None):
    """Delete every other build. Irreversible: run only after the new build passed."""
    active = installed_build(flash, data, public)
    tidy(flash)
    mirror(flash)  # Before the first file of a build the second selector may name goes.
    drop_spare(flash)
    for left in (data/"Bird/runtime").glob(".*.deleting"):
        clear(left)
    drop(data/"Bird/runtime"/SCRATCH)
    for name in stored_builds(data):
        if name == active["release"]:
            continue
        files = [p for p in described(data, name) if os.path.lexists(p)]
        desc = read_description(*described(data, name), public) if len(files) == 2 else None
        roots = paths(flash, data, name)
        if desc is not None:
            # Names and sizes only. These bytes are about to be deleted, and
            # reading them all doubled the wait on the handheld.
            candidates = [(root, retirement_files(root, desc[key], content=False), desc[key])
                          for root, key in zip(roots, ("boot", "runtime"))]
            for root, present, tree in candidates:
                # On exFAT a cut can leave files whose blocks are marked free.
                # Under this name they count as temporary (card_map.OURS).
                if root == roots[1] and present is not None:
                    doomed = root.with_name(f".{name}.deleting")
                    os.rename(root, doomed)
                    root = doomed
                    sync_volume(data)
                retire(root, present, checkpoint, tree)
        else:  # A cut between its two halves, so nothing can start it or go back to it.
            if os.path.lexists(roots[1]):
                doomed = roots[1].with_name(f".{name}.deleting")
                os.rename(roots[1], doomed)
                sync_volume(data)
                clear(doomed)
            clear(roots[0])
            sync_volume(flash)
        for path in files:
            scratch = path.with_name(SCRATCH)
            os.replace(path, scratch)
            sync_volume(data)
            erase([scratch])
            checkpoint("cleanup")
        sync_volume(data)
    return dict(action="accepted", release=active["release"])


def revert_build(flash, data, public, *, running=None):
    """Before acceptance only: select the previous build again, deleting no build.
    `running` is the build that runs, on a handheld."""
    active = installed_build(flash, data, public)
    others = [n for n in stored_builds(data) if n != active["release"]]
    require(len(others) == 1, "no previous build to switch back to")
    previous = installed_build(flash, data, public, others[0])
    if previous["build"] > active["build"]:
        mirror(flash)  # A newer build that still waits for its try does not get it.
        sync_volume(flash)  # A retry after the selector already moved back.
        previous = active
    else:
        spare_for_going_back(flash, running)
        select_build(flash, data, previous, public)
    try:  # The older build may not know themes, so nobody would tidy theirs.
        if tidy_themes(flash):
            sync_volume(flash)
    except (OSError, ValueError):
        pass  # It went back. The next install tidies too.
    return dict(action="reverted", release=previous["release"])


def repair_build(flash, data, bundle, public, *, loader=None,
                 capacity=lambda path: shutil.disk_usage(path).free):
    """Rewrite only missing or damaged files of this exact build, then its selector."""
    target = verify_build(bundle, public, loader)
    boot, runtime = check_restore_target(flash, data, tree_of(target))
    start = fits_screen(flash, target)
    ready(flash)
    drop_gap(boot)
    charged = {}
    plans = []
    for root, key in ((runtime, "runtime"), (boot, "boot")):
        files = target[key]
        present = inventory(root, managed=files, interrupted=True) if os.path.lexists(root) else {}
        if key == "runtime" and "packs" in target:
            # What it holds, and what the card chose.
            files = with_packs(target, present_packs(target, root) | wanted_packs(data, target, root))
            require(all(os.path.lexists(bundle/key/name) for name in files if present.get(name) != files[name]),
                    "the bundle lacks a part this card needs")
        require(not any(name.split("/")[0].lower() == SCRATCH for name in files)
                and present.keys() <= files.keys(), "unexpected installed file")
        changes = [name for name in files if present.get(name) != files[name]]
        if changes:
            reserve(root.parent, key, write_budget(root, files, changes) + MARGIN, charged, capacity,
                    "restoration")
        plans.append((root, key, changes, os.path.lexists(root/SCRATCH)))
    for root, key, changes, interrupted in plans:
        root.mkdir(parents=True, exist_ok=True)
        if interrupted:
            drop(root/SCRATCH)
        for name in laid(changes):
            publish(bundle/key/name, root/name, target[key][name], root/SCRATCH)
        sync_volume(root)
    publish_description(bundle, data, target)
    if not (os.path.lexists(flash/SELECTOR) and record(flash/SELECTOR) == target["boot"][start]):
        select_build(flash, data, target, public)
    require(installed_build(flash, data, public) == target, "repair failed")
    return dict(action="repaired", release=target["release"], kernel_pieces=kernel_pieces(boot),
                system_pieces=pieces(runtime/SYSTEM))


def build_main(argv):
    parser = argparse.ArgumentParser(prog="offline.py", description="One-build bundles (docs/ONE_BUILD_UPDATE.md)")
    parser.add_argument("action", choices=["build-sign", "build-verify", "build-install", "build-accept",
                                           "build-revert", "build-repair"])
    parser.add_argument("--build", type=int, help="build-sign: this build's number")
    parser.add_argument("--follows", type=int, help="build-sign: lowest build it may replace")
    parser.add_argument("--packs", type=Path, metavar="LAYOUT",
                        help="build-sign: alpha-layout.json, when runtime/packs holds optional parts")
    parser.add_argument("--loader", choices=sorted(LOADERS), default=LOADER, metavar="SHA256",
                        help="build-verify, build-install, build-repair: the loader on the card, if not "+LOADER[:8])
    parser.add_argument("paths", type=Path, nargs="+")
    a = parser.parse_args(argv)
    shapes = {"build-sign": 2, "build-verify": 2, "build-install": 4, "build-accept": 3,
              "build-revert": 3, "build-repair": 4}
    if len(a.paths) != shapes[a.action]:
        parser.error({2: "give BUNDLE KEY", 3: "give FLASH DATA PUBLIC_KEY",
                      4: "give FLASH DATA BUNDLE PUBLIC_KEY"}[shapes[a.action]])
    if (a.action == "build-sign") != (a.build is not None and a.follows is not None):
        parser.error("--build and --follows belong to build-sign only, and it needs both")
    if shapes[a.action] > 2 and sys.platform == "darwin" and any(
            p.is_mount() or str(p.resolve()).startswith("/Volumes/") for p in a.paths[:2]):
        parser.error("use disposable directories on macOS, never write BIRD with macOS FAT")
    try:
        if a.action == "build-sign":
            needs, extras = None, []
            if a.packs:
                rows = {name: row for name, row in json.loads(a.packs.read_bytes())["parts"].items() if row["packed"]}
                needs = {name: row["requires"] for name, row in rows.items()}
                extras = [name for name, row in rows.items() if row.get("extra")]
            sign_build(a.paths[0], a.paths[1], a.build, a.follows, needs, extras)
            return
        if a.action == "build-verify":
            desc = verify_build(*a.paths, a.loader)
            print(encode({k: desc[k] for k in ("release", "build", "follows", "loaders", "options")}).decode())
            return
        flash, data, *rest = a.paths
        result = {"build-install": lambda: install_build(flash, data, *rest, loader=a.loader),
                  "build-accept": lambda: accept_build(flash, data, *rest),
                  "build-revert": lambda: revert_build(flash, data, *rest),
                  "build-repair": lambda: repair_build(flash, data, *rest, loader=a.loader)}[a.action]()
        print(encode(result).decode())
    except subprocess.CalledProcessError:
        parser.exit(1, f"offline.py: {a.action} stopped: signing failed\n")
    except (OSError, ValueError, KeyError, EOFError) as error:
        parser.exit(1, f"offline.py: {a.action} stopped: {error}\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0].startswith("build-"):
        return build_main(argv)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["sign", "verify", "plan", "install", "accept", "repair", "revert", "restore"])
    parser.add_argument("--release", help="explicit signed release for external repair")
    parser.add_argument("--selection", type=Path, help="restrict verify, plan or install to this selection")
    for field in ("flash", "data"):
        parser.add_argument(field, type=Path, nargs="?", help="required except for verify")
    for field in ("bundle", "key"):
        parser.add_argument(field, type=Path)
    # Before 3.13, --release between the action and the paths left no FLASH and DATA.
    a = parser.parse_intermixed_args(argv)
    if a.action == "verify":
        if a.flash or a.data:
            parser.error("verify takes only BUNDLE TRUSTED_PUBLIC")
    elif not a.flash or not a.data:
        parser.error("provide FLASH DATA BUNDLE KEY")
    if a.selection and a.action not in ("verify", "plan", "install"):
        parser.error("--selection is only for verify, plan and install")
    if (a.action in ("repair", "restore")) != bool(a.release):
        parser.error("repair and restore require --release")
    try:
        plan = None
        if a.selection:
            import selection
            plan = selection.read(a.selection)
        if a.action == "verify":
            meta = verify(a.bundle, a.key, plan=plan)
            print(encode(dict(base=meta["base"]["release"], target=meta["target"]["release"],
                              options=meta["target"]["options"])).decode())
            return
        if a.action == "plan":
            print(encode(preflight(a.flash, a.data, a.bundle, a.key, plan=plan)).decode())
            return
        if a.action == "sign":
            sign(a.flash, a.data, a.bundle, a.key)
            return
        if sys.platform == "darwin" and any(p.is_mount() or str(p.resolve()).startswith("/Volumes/")
                                            for p in (a.flash, a.data)):
            parser.error("use disposable directories on macOS, never write BIRD with macOS FAT")
        if a.action == "revert":
            revert(a.flash, a.data, a.bundle, a.key)
        elif a.action == "restore":
            restore(a.flash, a.data, a.bundle, a.key, a.release)
        elif a.action == "repair":
            repair(a.flash, a.data, a.bundle, a.key, a.release)
        else:
            install(a.flash, a.data, a.bundle, a.key, accept=a.action=="accept", plan=plan)
    except subprocess.CalledProcessError:
        reason = "signing failed" if a.action == "sign" else "signature verification failed"
        parser.exit(1, f"offline.py: {a.action} stopped: {reason}\n")
    except (OSError, ValueError, KeyError, EOFError) as error:
        parser.exit(1, f"offline.py: {a.action} stopped: {error}\n")


if __name__ == "__main__":
    main()
