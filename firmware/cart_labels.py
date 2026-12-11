"""Game label images for the cartridge shelf (.birdlabels), built off-device.

The shelf normally prints each game's short name on plain paper. When the user
has real label scans (fetched on their own machine, never shipped by birdOS),
this module turns them into one file the launcher can copy straight into a
cart's label well: every label pre-scaled to each well size the shelf pack
uses, pre-composited on the paper colour, dithered to RGB565.

The launcher maps the file, binary-searches the entry table by (path hash,
width, height) when it draws a cart, and copies only that label's rows. Mapping
is lazy, so only the labels actually on screen are ever read from the card.
A missing, stale or damaged file means paper and text, never an error.

File (little-endian):
  header (64 bytes): magic "BIRDLBL\\0", u32 version 1, u32 header bytes 64,
      u64 file bytes, u32 entry count, u32 entries offset, u8[16] identity
      (sha256 of the file with these bytes zeroed), zero padding.
  entries (16 bytes each, sorted by hash, w, h): u64 FNV-1a hash of the game's
      path below the game root ("GBA/Metroid Fusion (USA).gba"), u16 w, u16 h,
      u32 image offset.
  images: w*h RGB565 pixels, rows top to bottom, 4-byte aligned.
"""

from __future__ import annotations

import csv
import hashlib
import pathlib
import struct

import cart_theme as ct

MAGIC = b"BIRDLBL\0"
HEADER = 64
ENTRY = 16
FNV_OFFSET, FNV_PRIME = 0xCBF29CE484222325, 0x100000001B3

# birdOS folder -> the folder name slot-nes-snes's fetcher writes Labels/ under.
UPSTREAM_FOLDERS = {"FC": "NES", "MS": "SMS", "PS": "PS1", "PCE": "TG16", "LYNX": "Lynx",
                    "PICO": "PICO8"}

BAYER4 = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)


class CartLabelsError(Exception):
    pass


def fnv1a(data: bytes) -> int:
    h = FNV_OFFSET
    for b in data:
        h = ((h ^ b) * FNV_PRIME) & 0xFFFFFFFFFFFFFFFF
    return h


def game_key(relative_path: str) -> bytes:
    """The path below the game root, as the launcher sees it after /storage/roms/."""
    rel = relative_path.replace("\\", "/")
    for root in ("ROMS/", "/storage/roms/"):
        if rel.upper().startswith(root.upper()):
            rel = rel[len(root):]
    return rel.encode("utf-8")


def label_sizes(pack: ct.Pack, shell: int) -> list[tuple[int, int]]:
    """Every label well size the shell is drawn at (centre, sides)."""
    sizes = []
    for position in range(5):
        cell = pack.cell(shell, position)
        full = cell["full"]
        if cell["w"] and full[2] and full[3] and (full[2], full[3]) not in sizes:
            sizes.append((full[2], full[3]))
    return sizes


def to_565(rgb: tuple[int, int, int], x: int, y: int) -> int:
    t = BAYER4[(y & 3) * 4 + (x & 3)]
    r = min(255, rgb[0] + (t * 8) // 16)
    g = min(255, rgb[1] + (t * 4) // 16)
    b = min(255, rgb[2] + (t * 8) // 16)
    return (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)


def from_565(v: int) -> int:
    """RGB565 -> the framebuffer's XRGB8888, exactly as the launcher expands it."""
    r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
    return ((r << 3) | (r >> 2)) << 16 | ((g << 2) | (g >> 4)) << 8 | ((b << 3) | (b >> 2))


def fit_label(rgba: bytes, w: int, h: int, out_w: int, out_h: int,
              paper: tuple[int, int, int]) -> bytes:
    """Cover-fit (scale to fill, centre crop) over paper; RGB565 rows."""
    k = max(out_w / w, out_h / h)
    sw, sh, scaled = ct.scale_rgba(rgba, w, h, k)
    ox, oy = max(0, (sw - out_w) // 2), max(0, (sh - out_h) // 2)
    out = bytearray()
    for y in range(out_h):
        sy = min(sh - 1, y + oy)
        for x in range(out_w):
            sx = min(sw - 1, x + ox)
            o = (sy * sw + sx) * 4
            r, g, b, a = scaled[o : o + 4]
            # scale_rgba returns straight RGBA; put it on the paper.
            rgb = tuple((c * a + p * (255 - a) + 127) // 255 for c, p in zip((r, g, b), paper))
            out += struct.pack("<H", to_565(rgb, x, y))
    return bytes(out)


def find_label(labels: pathlib.Path, relative_path: str) -> pathlib.Path | None:
    rel = pathlib.PurePosixPath(game_key(relative_path).decode())
    if len(rel.parts) < 2:
        return None
    folder, stem = rel.parts[0], rel.stem
    for name in (folder, UPSTREAM_FOLDERS.get(folder, folder)):
        candidate = labels / name / f"{stem}.png"
        if candidate.is_file():
            return candidate
    return None


def read_inventory(path: pathlib.Path) -> list[str]:
    """Game paths (PLAY rows) from a library inventory.tsv."""
    with path.open(newline="") as f:
        rows = csv.DictReader(f, delimiter="\t")
        return [r["relative_path"] for r in rows if r.get("section") == "PLAY"]


def build(pack_bytes: bytes, games: list[tuple[str, bytes, int, int]]) -> bytes:
    """games: (relative path, label RGBA, w, h). Returns the .birdlabels file."""
    pack = ct.Pack(pack_bytes)
    paper = ((pack.paper >> 16) & 255, (pack.paper >> 8) & 255, pack.paper & 255)
    entries = []
    images = bytearray()
    for rel, rgba, w, h in games:
        key = game_key(rel)
        folder = key.split(b"/", 1)[0].decode()
        shell = pack.shell_for_folder(folder)
        for out_w, out_h in label_sizes(pack, shell):
            pixels = fit_label(rgba, w, h, out_w, out_h, paper)
            while len(images) % 4:
                images.append(0)
            entries.append((fnv1a(key), out_w, out_h, len(images)))
            images += pixels
    entries.sort()
    keys = [(e[0], e[1], e[2]) for e in entries]
    if len(set(keys)) != len(keys):
        raise CartLabelsError("two games share a path hash and size")
    base = HEADER + ENTRY * len(entries)
    table = b"".join(struct.pack("<QHHI", hsh, w, h, base + off) for hsh, w, h, off in entries)
    size = base + len(images)
    header = bytearray(HEADER)
    struct.pack_into("<8sIIQII", header, 0, MAGIC, 1, HEADER, size, len(entries), HEADER)
    data = bytearray(header + table + images)
    data[32:48] = hashlib.sha256(bytes(data)).digest()[:16]
    return bytes(data)


class Labels:
    def __init__(self, data: bytes):
        magic, version, header, size, count, entries = struct.unpack_from("<8sIIQII", data, 0)
        if magic != MAGIC or version != 1 or header != HEADER or size != len(data):
            raise CartLabelsError("not a birdOS labels file")
        self.data = data
        self.entries = {}
        for i in range(count):
            hsh, w, h, off = struct.unpack_from("<QHHI", data, entries + i * ENTRY)
            self.entries[hsh, w, h] = off

    def image(self, relative_path: str, w: int, h: int) -> int | None:
        return self.entries.get((fnv1a(game_key(relative_path)), w, h))


def draw_label_image(fb: bytearray, labels: Labels, cell: dict, offset: int) -> None:
    """Reference for the launcher's cart_draw_label_image: copy the clipped rows."""
    clip_x, clip_y, clip_w, clip_h = cell["clip"]
    full_x, full_y, full_w, _ = cell["full"]
    for row in range(clip_h):
        src = offset + ((clip_y - full_y + row) * full_w + (clip_x - full_x)) * 2
        dst = ((clip_y + row) * ct.SCREEN_W + clip_x) * 4
        for col in range(clip_w):
            v = labels.data[src + col * 2] | labels.data[src + col * 2 + 1] << 8
            struct.pack_into("<I", fb, dst + col * 4, from_565(v))
