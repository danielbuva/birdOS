"""Check the offline inline diagnostic. No combined image or install authority."""
from pathlib import Path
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


def mapped(text, image):
    symbols = {}
    for line in text.splitlines():
        start, length, kind, name = line.split()
        if name not in HOT:
            continue
        offset = int(start, 16) - 0x4a000000
        end = offset + int(length, 16)
        if (kind.lower() != "t" or not 0 <= offset < end <= len(image)
                or offset % 4 or end % 4 or name in symbols):
            raise ValueError(f"bad linked symbol {name}")
        symbols[name] = offset, image[offset:end]
    if set(symbols) != set(HOT):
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


def verify(directory):
    fit = headroom.fit
    spl = (directory/"control-spl.bin").read_bytes()
    baseline = (directory/"inline.itb").read_bytes()
    timed = (directory/"timed.itb").read_bytes()
    if fit.sha256(spl + baseline) != headroom.DIGESTS["inline"]:
        raise ValueError("clean inline rebuild mismatch")
    mode = check_pair(timed, (directory/"test-timed.bin").read_bytes())
    control = fit.parse_fit(baseline)
    before = control["/images/uboot"]["data"]
    after = fit.parse_fit(timed)["/images/uboot"]["data"]
    fit.verify_fit(timed, after, control["/images/atf"]["data"], control["/images/fdt-1"]["data"])
    if headroom.one.lz4.parse_environment(before) != headroom.one.lz4.parse_environment(after):
        raise ValueError("diagnostic environment mismatch")
    for prop in (b"bird,boot-ticks", b"bird,boot-file-bytes", b"bird,boot-detail"):
        if prop+b"\0" not in after or prop+b"\0" in before:
            raise ValueError("unexpected diagnostic properties")
    maps = {}
    expected = dict(MAPS, timed={"inline": MAPS["timed"], "init": INIT_MAP, "icache": CACHE_MAP}[mode])
    for name, digest in expected.items():
        data = (directory/(name+".map")).read_bytes()
        if fit.sha256(data) != digest:
            raise ValueError(f"changed {name} symbol map")
        maps[name] = data.decode()
    compare(mapped(maps["inline"], before), mapped(maps["timed"], after))
    return mode


if __name__ == "__main__":
    mode = verify(Path(sys.argv[1]))
    if sys.argv[2:] and sys.argv[2:] != ["--profile-" + mode]:
        raise ValueError("wrong diagnostic for requested build")
