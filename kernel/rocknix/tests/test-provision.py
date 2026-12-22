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
from payload import pack_overlay, recovery_only, ROCK, profile_wrapper, digest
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
# Alpha layout A takes the actual sector count, not the label on the card.
# Card A and B are the counts recorded in OFFLINE_UPDATE. For other sizes
# use deliberately uneven synthetic probes, not claimed vendor measurements.
capacity_probes = {gb: (gb * 10**9 // 512 - 2049, gb * 10**9 // 512 - 1)
                   for gb in (8, 16, 32, 128, 256)}
capacity_probes[64] = (121561088, 123473920)
for gb, (smaller, larger) in sorted(capacity_probes.items()):
    assert 0 < smaller < larger
    for boot_mib in (128, 192):
        end_of_bird = (16 + boot_mib) * MIB
        rows = []
        for sectors in (smaller, larger):
            parts = geometry("A", sectors, boot_mib=boot_mib)
            records = dict(tables(parts))
            assert set(records) == {0}
            entries = list(decode(records))
            assert entries == [(128, 12, 16 * MIB, boot_mib * MIB),
                               (0, 7, end_of_bird, sectors - end_of_bird)], (gb, sectors)
            assert entries[-1][2] + entries[-1][3] == sectors, (gb, sectors)
            rows.append(entries[-1])
        assert rows[1][3] - rows[0][3] == larger - smaller, gb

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
printf '%s\n' -L /tmp/cores/${CORE}_libretro.so "${LIBRETRO_DIRECTORY:-}" >"$BIRD_RETROARCH_ROOT/args"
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
    legacy = data/"States/gambatte"/game/"Name.state.auto"
    legacy.write_bytes(b"unattributed")
    battery = data/"Saves"/game/"Name.srm"
    battery.write_bytes(b"independent")
    providers = {}
    for binary, metadata in ("ab", "cb", "ad", "ab"):
        key = binary*64 + "_" + metadata*64
        managed = dict(env, BIRD_PROVIDER_ID=key, BIRD_PROVIDER_DIR="/verified",
                       BIRD_PROVIDER_CORE="gambatte")
        subprocess.run(cmd, env=managed, check=True)
        state = data/("States/gambatte_p1_" + key)/game
        assert state.is_dir() and f'savestate_directory = "{state}"' in (root/"append").read_text()
        saved = data/("Saves/gambatte_p1_" + key)/game
        assert saved.is_dir() and f'savefile_directory = "{saved}"' in (root/"append").read_text()
        assert (root/"args").read_text().splitlines() == ["-L", "/verified/gambatte_libretro.so", "/verified"]
        slot = state/"Name.state.auto"
        if key in providers:
            assert slot.read_bytes() == providers[key]
            assert (saved/"Name.srm").read_bytes() == b"ram" + providers[key]
        else:
            assert not slot.exists() and not (saved/"Name.srm").exists()
            providers[key] = key.encode()
            slot.write_bytes(providers[key])
            (saved/"Name.srm").write_bytes(b"ram" + providers[key])
    assert legacy.read_bytes() == b"unattributed"
    assert battery.read_bytes() == b"independent"
    (state.parent/"Linked.gb").symlink_to(legacy.parent, target_is_directory=True)
    assert subprocess.run(cmd[:-1]+[cmd[-1].replace("Name.gb", "Linked.gb")], env=managed).returncode != 0
    assert subprocess.run(cmd, env=dict(managed, BIRD_PROVIDER_CORE="mgba")).returncode != 0
    marker.write_text("future\n")
    assert subprocess.run(cmd, env=env).returncode != 0

# Verify the generated dispatcher and exact mount flags, using a regular
# directory as the mount double. No privileges, image, or loopback needed.
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    release = "v0.1.0-alpha.1-test"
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
    printf 'birdpack\t1\nid\t%s\nrelease\tv0.1.0-alpha.1-test\n' "$pack" >"$dir/pack.tsv"
    touch "$dir/$leaf"
    ln -s "$dir/$leaf" "$root/$leaf"
    if [[ $leaf == *.so ]]; then
        printf '%s\t123\t%064d\n%s\t45\t%064d\n' "$leaf" 1 "${leaf%.so}.info" 2 >>"$dir/pack.tsv"
        touch "$dir/${leaf%.so}.info"
        ln -s "$dir/${leaf%.so}.info" "$root/${leaf%.so}.info"
    fi
}
''' + runner + r'''
[ ! -e "$root/calls" ]
CONTENT=/storage/roms/GBC/SameCore.gbc
if bird_prepare_provider; then exit 1; fi
CONTENT=/storage/roms/GB/Game.gb
image=$root/storage/bird-data/Bird/runtime/v0.1.0-alpha.1-test/packs/core-gambatte.birdpack
mv "$image" "$image.bak"
if bird_prepare_provider; then exit 1; fi
echo broken >"$image"
if bird_prepare_provider; then exit 1; fi
[ ! -e "$root/calls" ]
mv "$image.bak" "$image"
mkdir "$root/retained"
echo retained >"$root/retained/gambatte_libretro.so"
bird_prepare_provider
test "$BIRD_PROVIDER_CORE" = gambatte
test "$BIRD_PROVIDER_ID" = "$(printf '%064d_%064d' 1 2)"
test "$BIRD_PROVIDER_DIR" = "$root/run/bird/packs/core-gambatte/usr/lib/libretro"
echo metadata >"$root/retained/gambatte_libretro.info"
bird_prepare_provider
[ "$(cat "$root/calls")" = core-gambatte ]
info=$root/usr/lib/libretro/gambatte_libretro.info
mv "$info" "$info.verified"
cp "$root/retained/gambatte_libretro.info" "$info"
if bird_prepare_provider; then exit 1; fi
test -z "${BIRD_PROVIDER_DIR:-}${BIRD_PROVIDER_CORE:-}${BIRD_PROVIDER_ID:-}"
mv "$info.verified" "$info"
bird_prepare_provider
grep -qx retained "$root/retained/gambatte_libretro.so"
grep -qx metadata "$root/retained/gambatte_libretro.info"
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


# One set of boot files for every unit: the slot comes from the card's data.
with tempfile.TemporaryDirectory() as tmp:
    dev = Path(tmp)
    script = (ROCK/"stock-root/bird-usb-link.sh").read_text()
    head = script[:script.index("step_fail() {")]
    for slot, expect in (("", 0), ("1\n", 1), ("2\n", 2), ("9\n", 9), ("12\n", 0), ("x\n", 0)):
        (dev/"usb-slot").unlink(missing_ok=True)
        if slot:
            (dev/"usb-slot").write_text(slot)
        out = subprocess.run(["bash", "-c", head + 'echo "$DEVICE_IP $HOST_IP $MAC $(printf birdos-link-%04d $((SLOT + 1)))"'],
                             env={"BIRD_USB_KEYS": str(dev/"authorized_keys"), "PATH": os.environ["PATH"]},
                             capture_output=True, text=True, check=True).stdout.split()
        assert out == [f"10.55.{expect}.1", f"10.55.{expect}.2", f"82:ba:1c:92:{0x78+expect:02x}",
                       f"birdos-link-{expect+1:04d}"], (slot, out)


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
