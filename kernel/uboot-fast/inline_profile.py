"""Check the offline inline diagnostic. No combined image or install authority."""
from pathlib import Path
import struct
import sys

import headroom


HOT = ("booti_setup", "sunxi_mmc_send_cmd", "fat_read_file", "ulz4fn", "memcpy", "memmove")
FIT_SHA = "66eb69a4e409b8c2e9031108c05a31a8258bcd3dd81a868ff4078ed6950c7f49"
GUEST_SHA = "ad8411eae9dbac3d17b8fc34789c241db493061b207857946e6b10620cad1864"
INIT_FIT = "83d0e15a1ece0583c9de624a5f639204fc75627d885356c1b4b4d069f306312e"
INIT_GUEST = "e9cbcffcfede81bcec55c308ed198d9ae3cab62742efa8034bb2ce6f6b30e07f"
INIT_MAP = "aa60534acbc43cbef1ee557a1c6cf716ab95ce352339ceff7865edfa9521391d"
CACHE_FIT = "64941ba45dbb50b5137c765079e142e324f4a4a8fe27a3523599f8158d5d2178"
CACHE_GUEST = "a8bcfdd5e95eb893e94106bc898023f017c9f077da9fbc4a86cfe7dc843e7365"
CACHE_MAP = "907fb312ee93b44dc7ef1bc93989252e92ce5176c71598b2a0a2ef5ecce3ef32"
MAPS = {
    "inline": "20214c3f3bafb75096096f2bf12716d7528397db67a0fda8d5de4bbba57d7d8b",
    "timed": "7dd920db204ab1ca027ff6ddcefa5215e179117bcd0ef4b9af580bef4a8598f7",
}


def check_pair(itb, entry):
    digest = headroom.fit.sha256(itb)
    pairs = {FIT_SHA: ("inline", GUEST_SHA), INIT_FIT: ("init", INIT_GUEST),
             CACHE_FIT: ("icache", CACHE_GUEST)}
    if digest not in pairs:
        raise ValueError("unexpected inline counter FIT")
    mode, guest = pairs[digest]
    if headroom.fit.sha256(entry) != guest:
        raise ValueError("unexpected inline counter guest")
    return mode


def mapped(text, image, names=HOT):
    symbols = {}
    for line in text.splitlines():
        start, length, kind, name = line.split()
        if name not in names:
            continue
        offset = int(start, 16) - 0x4a000000
        end = offset + int(length, 16)
        if (kind.lower() != "t" or not 0 <= offset < end <= len(image)
                or offset % 4 or end % 4 or name in symbols):
            raise ValueError(f"bad linked symbol {name}")
        symbols[name] = offset, image[offset:end]
    if set(symbols) != set(names):
        raise ValueError("missing linked symbols")
    return symbols


def compare(before, after):
    for name in HOT:
        a, old = before[name]
        b, new = after[name]
        print(f"{name} 0x{a:x} -> 0x{b:x} ({b-a:+d}), "
              f"{len(old)} B, {sum(x != y for x,y in zip(old,new))} changed bytes")
        if (b-a) % 64 or len(new) != len(old):
            raise ValueError(f"changed line offset or size for {name}")
        if name in ("ulz4fn", "memcpy", "memmove") and old != new:
            raise ValueError(f"changed decoder or copy routine {name}")


# The clean window has neither the tick ABI nor installation authority.
EARLY_FIT = "0c1c939039e553d3b706e5db86e4216e45a1ca805be39b3859efc612c9c329f0"
EARLY_GUEST = "3d311169d4cdd9701cafa828421725090a0cb6125f4d87bcabc755a83cacc689"
EARLY_MAP = "6c24869978b88c4018541862479c468eebe0c4d4651152dbc41fa11fc8bc376f"
INIT_SYMBOLS = ("board_init_f", "board_init_r", "icache_enable", "icache_disable",
                "invalidate_icache_all", "dm_init_and_scan", "serial_init")


def check_window(symbols, enabled):
    """Check direct calls inside the linked board_init_f, in linked address order."""
    start, body = symbols["board_init_f"]
    targets = {symbols[name][0]: name for name in INIT_SYMBOLS[2:]}
    calls = []
    for i, (op,) in enumerate(struct.iter_unpack("<I", body)):
        if op >> 26 == 0x25:  # A64 BL, signed imm26 in words
            address = start + 4 * (i + (op & 0x1ffffff) - (op & 0x2000000))
            if address in targets:
                calls.append(targets[address])
    expected = ["dm_init_and_scan", "serial_init"]
    if enabled:
        expected = ["icache_enable", *expected, "icache_disable", "invalidate_icache_all"]
    if calls != expected:
        raise ValueError(f"unexpected early cache window: {calls}")


def verify(directory, *, early=False):
    fit = headroom.fit
    variant = "early" if early else "timed"
    spl = (directory/"control-spl.bin").read_bytes()
    baseline = (directory/"inline.itb").read_bytes()
    trial = (directory/f"{variant}.itb").read_bytes()
    if fit.sha256(spl + baseline) != headroom.DIGESTS["inline"]:
        raise ValueError("clean inline rebuild mismatch")
    entry = (directory/f"test-{variant}.bin").read_bytes()
    if early:
        if fit.sha256(trial) != EARLY_FIT or fit.sha256(entry) != EARLY_GUEST:
            raise ValueError("unexpected clean cache FIT or guest")
        mode, digest = "clean-icache", EARLY_MAP
    else:
        mode = check_pair(trial, entry)
        digest = {"inline": MAPS["timed"], "init": INIT_MAP, "icache": CACHE_MAP}[mode]
    control = fit.parse_fit(baseline)
    before = control["/images/uboot"]["data"]
    after = fit.parse_fit(trial)["/images/uboot"]["data"]
    fit.verify_fit(trial, after, control["/images/atf"]["data"], control["/images/fdt-1"]["data"])
    if headroom.one.lz4.parse_environment(before) != headroom.one.lz4.parse_environment(after):
        raise ValueError("diagnostic environment mismatch")
    for prop in (b"bird,boot-ticks", b"bird,boot-file-bytes", b"bird,boot-detail"):
        if (prop+b"\0" in after) == early or prop+b"\0" in before:
            raise ValueError("unexpected diagnostic properties")
    maps = {}
    for name, expected in (("inline", MAPS["inline"]), (variant, digest)):
        data = (directory/(name+".map")).read_bytes()
        if fit.sha256(data) != expected:
            raise ValueError(f"changed {name} symbol map")
        maps[name] = data.decode()
    compare(mapped(maps["inline"], before), mapped(maps[variant], after))
    if early:
        for name, image, expected in (
            ("inline", before, "0f42be242c2c0bb0968b0017c2e5b35c7963dffa4c83ab6bdafd69171426747e"),
            ("early", after, "ba201fa86db0398d5432c8e3f6b22e3ad8741bf287dc563711a83bd900586373"),
        ):
            data = (directory/(name+".init")).read_bytes()
            if fit.sha256(data) != expected:
                raise ValueError(f"changed {name} init map")
            check_window(mapped(data.decode(), image, INIT_SYMBOLS), name == "early")
    return mode


if __name__ == "__main__":
    early = sys.argv[2:] == ["--clean-icache"]
    mode = verify(Path(sys.argv[1]), early=early)
    if not early and sys.argv[2:] and sys.argv[2:] != ["--profile-" + mode]:
        raise ValueError("wrong diagnostic for requested build")
