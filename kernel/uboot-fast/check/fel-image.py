#!/usr/bin/env python3
"""Check that sunxi-fel will load a loader file the way SPL loads it from the card.

    fel-image.py LOADER [--json]

LOADER is the file written at byte 8192 of a card (kernel/work/loader/loader.bin).
Nothing is sent to a device. This replays sunxi-tools' own rules (fel.c and
fit_image.c at 2549daa, December 2026) for the H616 family, which includes
the H700:

* the eGON header, its length and checksum, and the SPL size limit in FEL;
* the DT name in the SPL header, which must match a FIT configuration's
  description or sunxi-fel refuses the image;
* the FIT right after the SPL, uncompressed images with load addresses, and
  the entry point, which must stay BL31's;
* the control DTB, which sunxi-fel puts straight after U-Boot proper while SPL
  rounds that address up to 8 bytes. BL31 and proper look for it at the
  rounded address, so U-Boot proper's size must be a multiple of 8.

Exit 0 when sunxi-fel would place exactly what SPL places, 1 otherwise.
"""
import hashlib
import json
import struct
import sys

SPL_ADDR = 0x20000
# sunxi-tools soc_info.c, H616: the FEL stack swap buffer at 0x52a00 and the
# thunk at 0x53a00 bound the SPL. The smaller one wins.
FEL_SPL_LIMIT = min(0x52A00, 0x53A00) - SPL_ADDR
FEL_SRAM_END = 0x53A00 + 0x200
SPL_MIN_OFFSET = 0x8000
EGON_STAMP = 0x5F0A6C39


class Problem(Exception):
    pass


def u32(buf, off):
    return struct.unpack_from("<I", buf, off)[0]


def spl_header(raw):
    if len(raw) < 32 or raw[4:12] != b"eGON.BT0":
        raise Problem("no eGON.BT0 header at byte 4")
    length = u32(raw, 0x10)
    if length > len(raw) or length % 4:
        raise Problem(f"eGON length {length} is not inside the file or not a multiple of 4")
    total = (2 * u32(raw, 0x0C) - EGON_STAMP) & 0xFFFFFFFF
    total = (total - sum(struct.unpack_from(f"<{length // 4}I", raw))) & 0xFFFFFFFF
    if total:
        raise Problem("eGON checksum does not match")
    if length > FEL_SPL_LIMIT:
        raise Problem(f"SPL is {length} bytes and FEL on the H616 takes at most {FEL_SPL_LIMIT}")
    name = None
    if raw[0x14:0x17] == b"SPL" and raw[0x17] >= 2:
        off = u32(raw, 0x20)
        if not off or off >= length:
            raise Problem(f"SPL header points its DT name at {off:#x}, outside the SPL")
        name = raw[off:raw.index(b"\0", off)].decode()
    return length, name


def fdt_nodes(blob):
    magic, total, off_struct, off_strings = struct.unpack_from(">IIII", blob, 0)
    if magic != 0xD00DFEED:
        raise Problem("no FIT after the SPL")
    strings = blob[off_strings:]
    pos, path, nodes = off_struct, [], {}
    while True:
        tag, = struct.unpack_from(">I", blob, pos)
        pos += 4
        if tag == 1:
            end = blob.index(b"\0", pos)
            path.append(blob[pos:end].decode())
            nodes["/".join(path)] = {}
            pos = (end + 4) & ~3
        elif tag == 2:
            path.pop()
        elif tag == 3:
            size, nameoff = struct.unpack_from(">II", blob, pos)
            pos += 8
            name = strings[nameoff:strings.index(b"\0", nameoff)].decode()
            nodes["/".join(path)][name] = blob[pos:pos + size]
            pos = (pos + size + 3) & ~3
        elif tag == 4:
            continue
        elif tag == 9:
            return nodes, (total + 3) & ~3
        else:
            raise Problem("damaged FIT")


def text(props, key):
    value = props.get(key)
    return None if value is None else value.split(b"\0")[0].decode()


def cell(props, key):
    value = props.get(key)
    return None if value is None else struct.unpack(">I", value[-4:])[0]


def image(fit, nodes, ext, name):
    props = nodes.get("/images/" + name)
    if props is None:
        raise Problem(f"the configuration names image {name!r}, which the FIT lacks")
    if text(props, "compression") not in (None, "none"):
        raise Problem(f"image {name!r} is compressed and sunxi-fel only loads uncompressed images")
    if "data-offset" in props and "data-size" in props:
        start = ext + cell(props, "data-offset")
        outside = start
        data = fit[start:start + cell(props, "data-size")]
        if len(data) != cell(props, "data-size"):
            raise Problem(f"image {name!r} runs past the end of the file")
    elif "data" in props:
        outside = None
        data = props["data"]
    else:
        raise Problem(f"image {name!r} has no data")
    return {"name": name, "data": data, "outside": outside, "load": cell(props, "load"),
            "entry": cell(props, "entry"), "os": text(props, "os"), "arch": text(props, "arch")}


def check(raw):
    spl_len, dt_name = spl_header(raw)
    offset = max(spl_len, SPL_MIN_OFFSET)
    fit = raw[offset:]
    nodes, ext = fdt_nodes(fit)
    configs = {path: props for path, props in nodes.items()
               if path.startswith("/configurations/") and path.count("/") == 2}
    if not configs:
        raise Problem("the FIT has no configurations")
    if dt_name is not None:
        chosen = [p for p, props in configs.items() if text(props, "description") == dt_name]
        if not chosen:
            raise Problem(f"no FIT configuration is described as {dt_name!r}, so sunxi-fel stops")
        config = chosen[0]
    else:
        default = text(nodes.get("/configurations", {}), "default")
        config = "/configurations/" + default if default else sorted(configs)[0]
        if config not in configs:
            raise Problem(f"default configuration {default!r} is missing")
    props = configs[config]
    names = []
    if text(props, "firmware"):
        names.append(text(props, "firmware"))
    names += [n.decode() for n in props.get("loadables", b"").split(b"\0") if n]
    loaded = [image(fit, nodes, ext, n) for n in names]

    entry = None
    firmware_entry = None
    uboot = None
    for item in loaded:
        if item["load"] is None:
            raise Problem(f"image {item['name']!r} has no load address")
        if item["entry"] is not None:
            entry = item
            if item is loaded[0] and text(props, "firmware"):
                firmware_entry = item
        if uboot is None and item["os"] in ("u-boot", None):
            uboot = item
    if entry is None:
        raise Problem("no image has an entry point")
    if firmware_entry is not None and entry is not firmware_entry:
        raise Problem(f"loadable {entry['name']!r} carries an entry point, so sunxi-fel "
                      f"would skip {firmware_entry['name']!r}")
    if entry["arch"] != "arm64":
        raise Problem(f"entry image {entry['name']!r} is {entry['arch']}, not arm64")
    if uboot is None:
        raise Problem("no U-Boot image, so sunxi-fel loads no control DTB")
    fdt_name = text(props, "fdt")
    if not fdt_name:
        raise Problem("the configuration has no fdt")
    dtb = image(fit, nodes, ext, fdt_name)
    size = len(uboot["data"])
    if size % 8:
        raise Problem(f"U-Boot proper is {size} bytes. sunxi-fel puts the DTB at load+{size}, "
                      f"SPL and BL31 expect it at load+{size + (-size % 8)}")

    ranges = [(i["load"], i["load"] + len(i["data"]), i["name"]) for i in loaded]
    ranges.append((uboot["load"] + size, uboot["load"] + size + len(dtb["data"]), fdt_name))
    ranges.sort()
    for (a0, a1, an), (b0, b1, bn) in zip(ranges, ranges[1:]):
        if b0 < a1:
            raise Problem(f"{an!r} [{a0:#x}, {a1:#x}) overlaps {bn!r} [{b0:#x}, {b1:#x})")
    for start, end, name in ranges:
        if start < FEL_SRAM_END and end > SPL_ADDR:
            raise Problem(f"{name!r} loads to SRAM at {start:#x}, where the SPL and FEL live")

    # From a card, SPL reads an image outside the FIT header to its address
    # rounded up to 64 bytes, and one inside it to a buffer. It then copies
    # what is not in place, uncached: 8 bytes at a time if both ends are
    # aligned, otherwise single bytes (jump/patches/fit-direct.patch).
    copied, step = 0, 8
    for item, address in [(i, i["load"]) for i in loaded] + [(dtb, uboot["load"] + size)]:
        if item["outside"] is None:
            source = fit.index(item["data"])
        else:
            source = -(-address // 64) * 64 + item["outside"] % 512
            if source == address:
                continue
        copied += len(item["data"])
        if source % 8 or address % 8:
            step = 1
    payload = uboot["data"] + dtb["data"]
    return {
        "loader_sha256": hashlib.sha256(raw).hexdigest(),
        "spl_bytes": spl_len,
        "fel_spl_limit": FEL_SPL_LIMIT,
        "dt_name": dt_name,
        "configuration": config.rsplit("/", 1)[1],
        "images": [{"name": i["name"], "load": hex(i["load"]), "bytes": len(i["data"]),
                    "entry": None if i["entry"] is None else hex(i["entry"])} for i in loaded],
        "entry": hex(entry["entry"]),
        "dtb_at": hex(uboot["load"] + size),
        "spl_copied_bytes": copied,
        "spl_copy_step": step,
        # Same bytes as jump/fit-payload.py writes for this loader, so a FEL
        # boot runs exactly the proper that birdjump and the card run.
        "proper_payload_sha256": hashlib.sha256(payload).hexdigest(),
    }


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 2
    raw = open(argv[1], "rb").read()
    try:
        result = check(raw)
    except Problem as problem:
        print(f"fel-image: {problem}", file=sys.stderr)
        return 1
    if "--json" in argv[2:]:
        print(json.dumps(result, indent=2))
    else:
        print(f"loader {result['loader_sha256']}")
        print(f"SPL {result['spl_bytes']} bytes (FEL limit {result['fel_spl_limit']}), "
              f"DT name {result['dt_name']}")
        for item in result["images"]:
            print(f"  {item['name']}: {item['bytes']} bytes at {item['load']}"
                  + (f", entry {item['entry']}" if item["entry"] else ""))
        print(f"entry {result['entry']}, control DTB at {result['dtb_at']}")
        print(f"from a card, SPL copies {result['spl_copied_bytes']} bytes, "
              f"{result['spl_copy_step']} at a time")
        print(f"proper payload {result['proper_payload_sha256']}")
        print("ok: sunxi-fel places what SPL places")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
