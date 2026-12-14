#!/usr/bin/env python3
"""Decode actual MBR/EBR bytes, independently of the table generator."""
import hashlib
import io
import os
import shutil
import struct
import subprocess
import tempfile
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import components
from layout import geometry, tables, MIB
from payload import pack_overlay, configure_usb, recovery_only, ROCK, profile_wrapper, digest
from slot_trial import transfer, slot


def decode(records, sector=0, base=None):
    buf = records[sector]
    assert len(buf) == 512 and buf[510:] == b"\x55\xaa"
    for i in range(4):
        active, kind, start, length = struct.unpack_from("<B3xB3xII", buf, 446+i*16)
        if not kind:
            continue
        if kind == 15:
            yield from decode(records, (base or 0)+start, base or start)
        else:
            yield (active, kind, sector+start, length)


for sectors in (8*1024*MIB, 121561088, 1000144896, 2**32-1):
    for layout in "ABC":
        parts = geometry(layout, sectors)
        records = dict(tables(parts))
        entries = list(decode(records))
        assert entries[0] == (128, 12, 16*MIB, 128*MIB)
        assert len(entries) == dict(A=2, B=4, C=5)[layout]
        assert entries[-1][1] == 7 and sum(entries[-1][2:]) == sectors
        assert all(a[2]+a[3] <= b[2] for a, b in zip(entries, entries[1:]))
        for _, _, start, length in entries:
            assert not start % MIB
            assert all(not start <= s < start+length for s in records)
        assert parts["DATA"].index == dict(A=2, B=4, C=6)[layout]
        if layout != "A":
            assert entries[1][3] == 512*MIB and entries[-2][3] == (1024 if layout=="C" else 256)*MIB
    trial = geometry("A", sectors, boot_mib=192)
    assert list(decode(dict(tables(trial)))) == [
        (128, 12, 32768, 393216), (0, 7, 425984, sectors-425984)]
    assert trial["DATA"].length == geometry("A", sectors)["DATA"].length - 64*MIB
for layout, size in [("A", 0), ("A", 191), ("A", 192.0), ("B", 192), ("C", 192), ("control", 192)]:
    try:
        geometry(layout, 121561088, boot_mib=size)
    except ValueError:
        pass
    else:
        raise AssertionError("unexpected BIRD geometry accepted")
assert geometry("A", 425984+2048*MIB, boot_mib=192)["DATA"].length == 2048*MIB
try:
    geometry("A", 425984+2048*MIB-1, boot_mib=192)
except ValueError:
    pass
else:
    raise AssertionError("larger BIRD consumed the minimum DATA staging space")
for sectors in (121561088, 1000144896):
    parts = geometry("control", sectors)
    records = dict(tables(parts))
    assert list(decode(records)) == [
        (128, 12, 16*MIB, 128*MIB),
        (0, 131, 163577856//512, 8589934592//512),
        (0, 7, 8753512448//512, sectors-8753512448//512)]
    assert set(records) == {0, 144*MIB, 145*MIB}
    assert parts["DATA"].index == 6
for size in (-1, 0, 1024*MIB, 2**32):
    for layout in ("A", "B", "C", "control"):
        try:
            geometry(layout, size)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid card size")

with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    target = folder/"inactive"
    target.write_bytes(b"unchanged")
    for stream, size, space in ((b"test", 4, 3), (b"abc", 4, 4)):
        try:
            transfer(io.BytesIO(stream), target, size, space, lambda _: None)
        except ValueError:
            if size > space:
                assert target.read_bytes() == b"unchanged"
        else:
            raise AssertionError("accepted invalid slot payload")
    transfer(io.BytesIO(b"good"), target, 4, 4, lambda _: None)
    assert target.read_bytes() == b"good"
    hook = folder/"post-flash.sh"
    hook.write_text("SYSTEM_SOURCE=/dev/mmcblk0p3\n")
    assert slot(folder) == 3
    hook.write_text(hook.read_text()+"SYSTEM_SOURCE=/dev/mmcblk0p2\n")
    try:
        slot(folder)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted split slot binding")

with tempfile.TemporaryDirectory() as temp:
    overlay = Path(temp)
    (overlay/"opt/bird").mkdir(parents=True)
    (overlay/"opt/bird/bird-fat-check").touch()
    for name in ("bird-card-mode.sh", "bird-card-apply.sh", "bird-card-update.sh"):
        (overlay/name).write_bytes((ROCK/"stock-root"/name).read_bytes())
    recovery_only(overlay)
    assert sorted(p.name for p in overlay.glob("*.sh")) == ["bird-card-mode.sh"]
    assert (overlay/"opt/bird/bird-fat-check").is_file()
    mode = (overlay/"bird-card-mode.sh").read_text()
    apply = mode[mode.index("apply_update() {"):mode.index("serve_card() {")]
    subprocess.run(["sh", "-ec", apply+'\nUPDATE="$1/bird-card-update.sh"; apply_update',
                    "test", overlay], check=True)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    card = root/"flash"
    (card/"bird").mkdir(parents=True)
    runner = card/"bird/run-content.sh"
    shutil.copyfile(ROCK/"stock-root/run-content.sh", runner)
    source = root/"runemu.sh"
    source.write_text(r'''#!/bin/bash
ROMNAME=$1
CORE=gambatte
RETROARCH_APPEND_CONFIG=$BIRD_RETROARCH_ROOT/append
SET_SETTINGS_TMP=/dev/null
if false; then
    rm ${ROMNAME}.nvmem*
    echo unused &>>${OUTPUT_LOG}
    echo unused &>>${OUTPUT_LOG}
fi
printf '%s\n' 'menu_driver = "rgui"' 'savestate_directory = "old"' >"$RETROARCH_APPEND_CONFIG"
(true >${SET_SETTINGS_TMP})
    ### Enable RetroArch Network Control
''')
    rows = []
    try:
        profile_wrapper(card, rows, source)
    except ValueError:
        pass
    else:
        raise AssertionError("unverified vendor wrapper")
    with patch("payload.RUNEMU_SHA", digest(source)):
        profile_wrapper(card, rows, source)
    wrapper = card/"bird/runemu-profile.sh"
    assert wrapper.stat().st_mode & 0o777 == int(rows[0][2], 8) == 0o755
    assert rows[0][-1] == digest(wrapper) and 'rm ${ROMNAME}' not in wrapper.read_text()
    wrapper.write_text(wrapper.read_text().replace("RAD_DATA=/storage", "RAD_DATA=$BIRD_RETROARCH_ROOT/storage"))
    data = root/"storage/bird-data"
    marker = data/"Bird/state/save-profile"
    marker.parent.mkdir(parents=True)
    marker.write_text("bird-saves-v1\n")
    game = "GB/A & B/Name.gb"
    # No system.cfg, so the real direct runner must hand off to the wrapper.
    cmd = ["bash", runner, "--retroarch", "gb", "gambatte", "/storage/roms/"+game]
    env = dict(os.environ, BIRD_RETROARCH_ROOT=str(root))
    subprocess.run(cmd, env=env, check=True)
    cfg = (root/"append").read_text()
    assert 'menu_driver = "rgui"' in cfg and '"old"' not in cfg
    for key, path in (("savefile", data/"Saves"/game), ("savestate", data/"States/gambatte"/game)):
        assert path.is_dir() and f'{key}_directory = "{path}"' in cfg
    marker.write_text("future\n")
    assert subprocess.run(cmd, env=env).returncode != 0

# Verify the generated dispatcher and exact mount flags, using a regular
# directory as the mount double. No privileges, image, or loopback needed.
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    release = "v6.23-test"
    packs = root/"storage/bird-data/Bird/runtime"/release/"packs"
    packs.mkdir(parents=True)
    hashes = {}
    for name in ("core-gambatte", "mpv"):
        payload = (name+" pack bytes").encode()
        hashes[name] = hashlib.sha256(payload).hexdigest()
        (packs/(name+".birdpack")).write_bytes(payload)
    runner = components.render(release, ["music", "sys-gb"], hashes)
    runner = runner.replace("/run/bird/packs/", "$root/run/bird/packs/").replace(
        "/storage/bird-data/", "$root/storage/bird-data/").replace('"/$leaf"', '"$root/$leaf"')
    script = root/"test.sh"
    script.write_text(r'''set -eu
root=$1
SESSION_MODE=content
KIND=1
BIRD_EMULATOR=retroarch
BIRD_CORE=gambatte
CONTENT="/storage/roms/GB/Game.gb"
mount() {
    [ "$1 $2 $3 $4" = "-t squashfs -o loop,ro,nodev,nosuid" ] || return 1
    [ "$5" = "$file" ] && [ "$6" = "$dir" ] || return 1
    echo "$pack" >>"$root/calls"
    mkdir -p "$dir/${leaf%/*}" "$root/${leaf%/*}"
    printf 'birdpack\t1\nid\t%s\nrelease\tv6.23-test\n' "$pack" >"$dir/pack.tsv"
    touch "$dir/$leaf"
    ln -s "$dir/$leaf" "$root/$leaf"
}
''' + runner + r'''
[ ! -e "$root/calls" ]
CONTENT=/storage/roms/GBC/SameCore.gbc
if bird_prepare_provider; then exit 1; fi
CONTENT=/storage/roms/GB/Game.gb
image=$root/storage/bird-data/Bird/runtime/v6.23-test/packs/core-gambatte.birdpack
mv "$image" "$image.bak"
if bird_prepare_provider; then exit 1; fi
echo broken >"$image"
if bird_prepare_provider; then exit 1; fi
[ ! -e "$root/calls" ]
mv "$image.bak" "$image"
bird_prepare_provider
bird_prepare_provider
[ "$(cat "$root/calls")" = core-gambatte ]
echo stale >"$root/run/bird/packs/core-gambatte/pack.tsv"
if bird_prepare_provider; then exit 1; fi
KIND=6
CONTENT=/storage/media/WATCH/a.mkv
if bird_prepare_provider; then exit 1; fi
CONTENT=/storage/media/LISTEN/a.mp3
bird_prepare_provider
[ "$(tail -1 "$root/calls")" = mpv ]
''')
    subprocess.run(["bash", script, root], check=True)


with tempfile.TemporaryDirectory() as tmp:
    card = Path(tmp)
    link = card/"bird/bird-usb-link.sh"
    link.parent.mkdir()
    original = (ROCK/"stock-root"/link.name).read_text()
    for number in (0, 1, 2, 9):
        link.write_text(original)
        configure_usb(card, number)
        content = link.read_text()
        assert (content == original) == (number == 0)
        assert f"DEVICE_IP=10.55.{number}.1" in content
        assert f"HOST_IP=10.55.{number}.2" in content
        assert f"birdos-link-{number+1:04d}" in content
        for suffix in ("b1", "b2"):
            assert f"82:ba:1c:92:{0x78+number:02x}:{suffix}" in content


if shutil.which("cpio"):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        root = folder/"overlay"
        launcher = root/"opt/bird/bird-launcher"
        launcher.parent.mkdir(parents=True)
        launcher.write_bytes(b"launcher")
        for number in (1, 2):
            for path in (root, launcher.parent, launcher):
                os.utime(path, (number, number))
            pack_overlay(root, folder/str(number))
        assert (folder/"1").read_bytes() == (folder/"2").read_bytes()
        launcher.write_bytes(b"different")
        pack_overlay(root, folder/"3")
        assert (folder/"1").read_bytes() != (folder/"3").read_bytes()
else:
    print("skip - cpio unavailable for overlay determinism")
