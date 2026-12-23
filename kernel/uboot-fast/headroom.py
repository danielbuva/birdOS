"""Addresses, bounds and FIT checks shared by the offline loader tools."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lz4_frame as lz4

SLOT = 40960  # The SPL's length. The FIT follows it.
LINUX_LOAD = 0x40200000
STAGING = 0x44000000
WINDOW = STAGING - LINUX_LOAD
ALIGNMENT = 2 << 20
LINUX_MAGIC = b"ARM\x64"
FIT_DATE_EPOCH = 1782880744
FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def zstd_content_size(frame: bytes) -> int:
    """The decoded size a zstd frame declares. The loader decodes one frame,
    block by block, straight to the Linux address, so refuse what it would
    not take: a dictionary, a missing size or anything after the frame."""
    if len(frame) < 6 or frame[:4] != ZSTD_MAGIC:
        raise ValueError("kernel is not a zstd frame")
    descriptor = frame[4]
    if descriptor & 0x08 or descriptor & 0x03:
        raise ValueError("zstd kernel uses a reserved bit or a dictionary")
    single = descriptor & 0x20
    width = (0 if not single else 1, 2, 4, 8)[descriptor >> 6]
    if not width:
        raise ValueError("zstd kernel does not declare its size")
    at = 5 + (0 if single else 1)
    if len(frame) < at + width:
        raise ValueError("zstd kernel header is cut short")
    return int.from_bytes(frame[at:at + width], "little") + (256 if width == 2 else 0)


def decode_kernel(frame: bytes, output_limit: int) -> bytes:
    """Decode the stored kernel, LZ4 or zstd, as the loader tells them apart:
    by the first four bytes."""
    if frame[:4] != ZSTD_MAGIC:
        return lz4.parse_lz4_frame(frame, output_limit=output_limit).output
    import subprocess
    size = zstd_content_size(frame)
    if not 0 < size <= output_limit:
        raise ValueError("uncompressed kernel does not fit before the staging buffer")
    # The reference decoder stops with an error on a bad checksum or on
    # bytes after the one frame that are not another frame.
    image = subprocess.run(["zstd", "-q", "-d", "-c"], input=frame, stdout=subprocess.PIPE, check=True).stdout
    if len(image) != size:
        raise ValueError("zstd kernel holds more than one frame or the wrong size")
    return image


def validate_kernel(frame: bytes, temporary: int, compressed_bound: int) -> int:
    if not 0 < len(frame) <= compressed_bound or LINUX_LOAD + compressed_bound > temporary:
        raise ValueError("compressed kernel does not fit the staging window")
    return validate_image(decode_kernel(frame, temporary - LINUX_LOAD), temporary)


def validate_image(image: bytes, temporary: int) -> int:
    if len(image) < 64 or image[56:60] != LINUX_MAGIC:
        raise ValueError("kernel has no ARM64 Image header")
    text_offset, image_size, flags = struct.unpack_from("<QQQ", image, 8)
    # U-Boot keeps a kernel that permits arbitrary aligned placement at
    # ALIGN(image - text_offset, 2 MiB) + text_offset.
    if text_offset != 0 or not flags & 8 or LINUX_LOAD % ALIGNMENT:
        raise ValueError("kernel cannot run at the existing aligned entry address")
    if not len(image) <= image_size <= temporary - LINUX_LOAD:
        raise ValueError("uncompressed kernel does not fit before the staging buffer")
    return image_size


def parse_environment(binary: bytes) -> dict[str, int]:
    names = (
        "kernel_addr_r",
        "kernel_comp_addr_r",
        "kernel_comp_size",
        "fdt_addr_r",
        "scriptaddr",
        "pxefile_addr_r",
        "fdtoverlay_addr_r",
        "ramdisk_addr_r",
    )
    values: dict[str, int] = {}
    for name in names:
        marker = (name + "=").encode("ascii")
        matches = []
        cursor = 0
        while True:
            found = binary.find(marker, cursor)
            if found < 0:
                break
            end = binary.find(b"\0", found)
            if end < 0:
                raise ValueError(f"unterminated U-Boot environment value: {name}")
            raw = binary[found + len(marker):end]
            try:
                matches.append(int(raw, 16))
            except ValueError as error:
                raise ValueError(f"invalid U-Boot environment value: {name}") from error
            cursor = end + 1
        unique = set(matches)
        if len(unique) != 1:
            raise ValueError(f"ambiguous or missing U-Boot environment value: {name}")
        values[name] = unique.pop()
    return values


def fail(message: str) -> None:
    raise SystemExit(f"error: {message}")


def c_string(data: bytes) -> str:
    if not data.endswith(b"\0") or b"\0" in data[:-1]:
        fail("malformed FIT string property")
    return data[:-1].decode("ascii")


def parse_fit(blob: bytes) -> dict[str, dict[str, bytes]]:
    """Return FIT/FDT properties indexed by absolute node path."""

    if len(blob) < 40:
        fail("FIT is shorter than its header")
    (
        magic,
        total_size,
        structure_offset,
        strings_offset,
        reserve_offset,
        version,
        last_compatible_version,
        _boot_cpu,
        strings_size,
        structure_size,
    ) = struct.unpack_from(">10I", blob)
    if magic != FDT_MAGIC:
        fail("FIT magic is invalid")
    if total_size != len(blob):
        fail(f"FIT size is not exact ({total_size} != {len(blob)})")
    if version != 17 or last_compatible_version != 2:
        fail("FIT version authority changed")
    if reserve_offset < 40:
        fail("FIT reserve-map offset is invalid")
    structure_end = structure_offset + structure_size
    strings_end = strings_offset + strings_size
    if structure_end > len(blob) or strings_end > len(blob):
        fail("FIT table exceeds artifact bounds")

    strings = blob[strings_offset:strings_end]
    properties: dict[str, dict[str, bytes]] = {}
    stack: list[str] = []
    position = structure_offset
    saw_end = False
    while position < structure_end:
        if position + 4 > structure_end:
            fail("truncated FIT structure token")
        token = struct.unpack_from(">I", blob, position)[0]
        position += 4
        if token == FDT_BEGIN_NODE:
            try:
                name_end = blob.index(0, position, structure_end)
            except ValueError:
                fail("unterminated FIT node name")
            try:
                name = blob[position:name_end].decode("ascii")
            except UnicodeDecodeError:
                fail("non-ASCII FIT node name")
            position = (name_end + 4) & ~3
            stack.append(name)
            path = "/" + "/".join(part for part in stack if part)
            if path in properties:
                fail(f"duplicate FIT node: {path}")
            properties[path] = {}
        elif token == FDT_END_NODE:
            if not stack:
                fail("unbalanced FIT end-node token")
            stack.pop()
        elif token == FDT_PROP:
            if not stack or position + 8 > structure_end:
                fail("malformed FIT property token")
            length, name_offset = struct.unpack_from(">II", blob, position)
            position += 8
            if name_offset >= len(strings):
                fail("FIT property name offset is invalid")
            try:
                property_end = strings.index(0, name_offset)
            except ValueError:
                fail("unterminated FIT property name")
            try:
                name = strings[name_offset:property_end].decode("ascii")
            except UnicodeDecodeError:
                fail("non-ASCII FIT property name")
            value_end = position + length
            if value_end > structure_end:
                fail("FIT property exceeds structure bounds")
            value = blob[position:value_end]
            position = (value_end + 3) & ~3
            path = "/" + "/".join(part for part in stack if part)
            if name in properties[path]:
                fail(f"duplicate FIT property: {path}:{name}")
            properties[path][name] = value
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            saw_end = True
            break
        else:
            fail(f"unknown FIT structure token: {token}")
    if not saw_end or stack:
        fail("FIT structure is incomplete")
    return properties


def verify_fit(blob: bytes, uboot: bytes, bl31: bytes, control_fdt: bytes) -> None:
    properties = parse_fit(blob)
    expected_nodes = {"/", "/images", "/images/uboot", "/images/atf",
                      "/images/fdt-1", "/configurations",
                      "/configurations/config-1"}
    if set(properties) != expected_nodes:
        fail("FIT node inventory changed")

    uboot_node = properties["/images/uboot"]
    atf_node = properties["/images/atf"]
    fdt_node = properties["/images/fdt-1"]
    config = properties["/configurations/config-1"]
    if uboot_node.get("data") != uboot:
        fail("FIT U-Boot component differs from u-boot-nodtb.bin + u-boot.dtb")
    if atf_node.get("data") != bl31:
        fail("FIT ATF component differs from the pinned BL31")
    if fdt_node.get("data") != control_fdt:
        fail("FIT control FDT differs from u-boot.dtb")
    if c_string(uboot_node.get("type", b"")) != "standalone":
        fail("FIT U-Boot component type changed")
    if c_string(atf_node.get("type", b"")) != "firmware":
        fail("FIT ATF component type changed")
    if c_string(fdt_node.get("type", b"")) != "flat_dt":
        fail("FIT control-FDT component type changed")
    if c_string(config.get("firmware", b"")) != "atf":
        fail("FIT firmware selection changed")
    if c_string(config.get("loadables", b"")) != "uboot":
        fail("FIT U-Boot selection changed")
    if c_string(config.get("fdt", b"")) != "fdt-1":
        fail("FIT control-FDT selection changed")
    timestamp = properties["/"].get("timestamp")
    if timestamp != struct.pack(">I", FIT_DATE_EPOCH):
        found = int.from_bytes(timestamp or b"", "big")
        fail(f"FIT timestamp authority changed ({found} != {FIT_DATE_EPOCH})")


def check_map(env, ram_mib, *, dtb, initrd, selector, reserved=()):
    """Conservative peak windows for the pinned TF1 path, end exclusive.

    Keep both work buffers disjoint for either direction. Budget the larger
    of compressed input, expanded bytes and the ARM64 reservation. SPL's
    relocated stack and BSS are dead by the time extlinux loads files.
    """
    if ram_mib not in (512, 1024, 2048):
        raise ValueError("unsupported RAM map")
    if {env["kernel_addr_r"], env["kernel_comp_addr_r"]} != {LINUX_LOAD, STAGING}:
        raise ValueError("unexpected buffers")
    if not 0 < env["kernel_comp_size"] <= WINDOW:
        raise ValueError("compressed window overlaps adjacent buffer")
    top = 0x40000000 + (ram_mib << 20)
    # Model a 96 MiB high exclusion for the 64.125 MiB malloc pool,
    # 16 MiB stack, relocation and tables. Also covers the high Linux
    # reservations observed on 2 GiB. Smaller maps remain simulated.
    regions = [
        (0x40000000, 0x40040000, "BL31 / secmon"),
        (LINUX_LOAD, STAGING, "low buffer"),
        (STAGING, STAGING + WINDOW, "high buffer"),
        (0x47fff000, 0x48000000, "Linux reserved page"),
        (0x4a000000, 0x4a100000, "initial U-Boot"),
        (top - (96 << 20), top, "high exclusion"),
        *reserved,
    ]
    for name, size in (("fdt_addr_r", dtb + 0x3000), ("scriptaddr", 1 << 20),
                       ("pxefile_addr_r", selector + 1), ("fdtoverlay_addr_r", 1 << 20),
                       ("ramdisk_addr_r", initrd)):
        regions.append((env[name], env[name] + size, name))
    if min(dtb, initrd, selector) <= 0:
        raise ValueError("invalid handoff size")
    end = 0x40000000
    for start, stop, name in sorted(regions):
        if not end <= start < stop <= top:
            raise ValueError(f"overlap or out-of-RAM region at {name}")
        end = stop
    return regions
