"""Build-time cartridge shelf themes (themes/<id>/theme.json, kind "cart-shelf").

The launcher never decodes an image, blends, scales or lays out a font from a
file it has to parse. This module does all of that on the build machine and
writes one flat, little-endian pack (`.birdtheme`) that the launcher maps
read-only and copies from:

* the full-screen backdrop (wood plus the slot front), BGRX;
* for every cart shell, five pre-composited "cells": the cart already drawn
  over the exact backdrop pixels it covers, at the centre position and at the
  two side positions (side carts are 0.78 scale, as slot draws them). Each side
  comes in a "uniform" variant (neighbouring centre cart is the same width,
  exact slot spacing) and a "wide" variant (centre cart is 360 px wide), so
  cells never overlap whatever mix of shells a list holds;
* each cell's label rectangle, painted flat paper, plus the text layout limits
  slot uses for its title card;
* slot's label font, rasterised by slot's own code (fontdue) at every pixel
  size from `min_px` to `max_px`, as 4-bit coverage, with a 16-entry
  ink-on-paper colour table so drawing a glyph is a table lookup, never a
  blend.

Systems map to shells by catalogue folder; unknown folders use `fallback`.

Pure Python (zlib only), so it runs the same on macOS and Linux.
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import math
import pathlib
import struct
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
THEMES = ROOT / "themes"

SCREEN_W, SCREEN_H = 720, 480
CART_W = 360  # slot's CART_W, the GBA cart width
CART_H = 212
MOUTH_TOP = 422  # slot's band: OUT_H - MOUTH_H
GAP_SHARE = 0.11  # 1 - (1 + 0.78) / 2 at rest

MAGIC = b"BIRDCRT\0"
VERSION = 1
HEADER_BYTES = 128
SHELL_RECORD_BYTES = 192
CELL_RECORD_BYTES = 32
CELL_NAMES = ("centre", "left", "right", "left_wide", "right_wide")
FONT_FIRST, FONT_LAST = 32, 95  # space .. underscore: catalogue names are upper case
SYSTEM_RECORD_BYTES = 20  # folder[16] + u32 shell
RUNS_FLAG = 0x80000000  # on an image offset: the image is colour runs, not pixels
RUN_MAX = 255
MEDIA_KINDS = ("LISTEN", "READ", "WATCH")

# slot: Look.portrait (retro_cart.rs) and the GB/GBC mould (cart.rs). Portrait
# labels keep PAD above and below and split the room into MAX_LINES rows.
PORTRAIT = {
    "nes", "famicom", "gg", "sms", "segacard", "jewel_us", "jewel_eu",
    "jewel_jp", "jewel_double", "hucard", "sgx", "a2600", "a7800", "cps2",
    "pico8", "gb", "gbc",
}


class CartThemeError(SystemExit):
    pass


# --------------------------------------------------------------------------
# PNG in and out (8-bit RGB/RGBA, non-interlaced: what every asset here is)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_png(path: pathlib.Path) -> tuple[int, int, bytearray]:
    """Return (width, height, RGBA bytes)."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise CartThemeError(f"{path}: not a PNG")
    pos, idat = 8, bytearray()
    width = height = colour = 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or colour not in (2, 6) or interlace:
                raise CartThemeError(f"{path}: need 8-bit RGB/RGBA non-interlaced PNG")
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    channels = 4 if colour == 6 else 3
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    out = bytearray(width * height * channels)
    prev = bytearray(stride)
    src = 0
    for y in range(height):
        kind = raw[src]
        line = bytearray(raw[src + 1 : src + 1 + stride])
        src += 1 + stride
        if kind == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 255
        elif kind == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif kind == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                upper_left = prev[i - channels] if i >= channels else 0
                line[i] = (line[i] + _paeth(left, prev[i], upper_left)) & 255
        out[y * stride : (y + 1) * stride] = line
        prev = line
    if channels == 3:
        rgba = bytearray(width * height * 4)
        rgba[0::4], rgba[1::4], rgba[2::4] = out[0::3], out[1::3], out[2::3]
        rgba[3::4] = b"\xff" * (width * height)
        return width, height, rgba
    return width, height, out


def write_png(path: pathlib.Path, width: int, height: int, bgrx: bytes) -> None:
    """Write a BGRX framebuffer image as an RGB PNG (previews, tests)."""
    rows = bytearray()
    for y in range(height):
        row = bgrx[y * width * 4 : (y + 1) * width * 4]
        rgb = bytearray(width * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
        rows += b"\x00" + rgb

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


# --------------------------------------------------------------------------
# Image helpers (RGBA, straight alpha)


def scale_rgba(src: bytes, w: int, h: int, scale: float) -> tuple[int, int, bytearray]:
    """Bilinear resample on premultiplied alpha, like a GL_LINEAR texture draw."""
    dw, dh = max(1, round(w * scale)), max(1, round(h * scale))
    pre = [0.0] * (w * h * 4)
    for i in range(w * h):
        a = src[i * 4 + 3]
        pre[i * 4] = src[i * 4] * a
        pre[i * 4 + 1] = src[i * 4 + 1] * a
        pre[i * 4 + 2] = src[i * 4 + 2] * a
        pre[i * 4 + 3] = a * 255.0
    sx, sy = w / dw, h / dh

    def steps(count: int, step: float, limit: int) -> list[tuple[int, int, float]]:
        """For each target line the two source lines around it and the second one's share."""
        found = []
        for at in range(count):
            exact = (at + 0.5) * step - 0.5
            first = min(max(math.floor(exact), 0), limit - 1)
            found.append((first, min(first + 1, limit - 1), min(max(exact - first, 0.0), 1.0)))
        return found

    columns = [(x0 * 4, x1 * 4, tx, 1 - tx) for x0, x1, tx in steps(dw, sx, w)]
    rows: dict[int, list[tuple[float, float, float, float]]] = {}

    def across(y: int) -> list[tuple[float, float, float, float]]:
        """A source row at the target's width. Several target rows need the same one."""
        if y not in rows:
            row = pre[y * w * 4:(y + 1) * w * 4]
            rows[y] = [(row[i] * kx + row[j] * tx, row[i + 1] * kx + row[j + 1] * tx,
                        row[i + 2] * kx + row[j + 2] * tx, row[i + 3] * kx + row[j + 3] * tx)
                       for i, j, tx, kx in columns]
        return rows[y]

    out = bytearray(dw * dh * 4)
    o = 0
    for y0, y1, ty in steps(dh, sy, h):
        ky = 1 - ty
        for (r0, g0, b0, a0), (r1, g1, b1, a1) in zip(across(y0), across(y1)):
            a = (a0 * ky + a1 * ty) / 255.0
            if a > 0:
                r = round((r0 * ky + r1 * ty) / a)
                g = round((g0 * ky + g1 * ty) / a)
                b = round((b0 * ky + b1 * ty) / a)
                out[o] = r if r < 255 else 255
                out[o + 1] = g if g < 255 else 255
                out[o + 2] = b if b < 255 else 255
                a = round(a)
                out[o + 3] = a if a < 255 else 255
            o += 4
        for y in [y for y in rows if y < y0]:
            del rows[y]
    return dw, dh, out


def over(dst_bgrx: bytearray, stride_px: int, x0: int, y0: int,
         src: bytes, w: int, h: int, clip: tuple[int, int, int, int]) -> None:
    """Composite straight-alpha RGBA over a BGRX canvas inside clip."""
    cx0, cy0, cx1, cy1 = clip
    for y in range(max(y0, cy0), min(y0 + h, cy1)):
        sy = y - y0
        for x in range(max(x0, cx0), min(x0 + w, cx1)):
            s = (sy * w + (x - x0)) * 4
            a = src[s + 3]
            if a == 0:
                continue
            d = (y * stride_px + x) * 4
            if a == 255:
                dst_bgrx[d], dst_bgrx[d + 1], dst_bgrx[d + 2] = src[s + 2], src[s + 1], src[s]
            else:
                inv = 255 - a
                dst_bgrx[d] = (src[s + 2] * a + dst_bgrx[d] * inv + 127) // 255
                dst_bgrx[d + 1] = (src[s + 1] * a + dst_bgrx[d + 1] * inv + 127) // 255
                dst_bgrx[d + 2] = (src[s] * a + dst_bgrx[d + 2] * inv + 127) // 255


# --------------------------------------------------------------------------
# Theme model


def drawn_shells(name: str, path: pathlib.Path, shells: dict):
    """The module that draws a theme's shells, and what it drew."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, module.faces(shells)


def load(theme_id: str, variant: str | None = None) -> dict:
    """A theme definition; variant (theme["variants"]) puts every system in one shell."""
    path = THEMES / theme_id / "theme.json"
    theme = json.loads(path.read_text())
    if theme.get("schema") != 1 or theme.get("id") != theme_id or theme.get("kind") != "cart-shelf":
        raise CartThemeError(f"{path}: need schema 1, id {theme_id}, kind cart-shelf")
    if tuple(theme["screen"]) != (SCREEN_W, SCREEN_H):
        raise CartThemeError(f"{path}: screen must be 720x480 (the RG34XX-SP panel)")
    theme["_dir"] = path.parent
    if "procedural" in theme:
        module, drawn = drawn_shells(f"cart_shells_{theme_id.replace('-', '_')}",
                                     path.parent / theme["procedural"], theme["shells"])
        theme["_module"] = module
        theme["_drawn"] = drawn
        faces = {name: {"w": w, "h": h, "label": list(label)} for name, (w, h, _, label) in drawn.items()}
    else:
        faces = json.loads((path.parent / theme["faces"]).read_text())
        for name, spec in theme.get("derived_faces", {}).items():
            if spec["from"] not in faces:
                raise CartThemeError(f"{path}: derived face {name} has no face {spec['from']}")
            faces[name] = dict(faces[spec["from"]])
    if variant is not None:
        spec = theme.get("variants", {}).get(variant)
        if spec is None:
            raise CartThemeError(f"{path}: no variant {variant!r}")
        keep = spec.get("keep", {})
        theme["systems"] = {folder: keep.get(folder, spec["shell"]) for folder in theme["systems"]}
        theme["systems"].update(keep)
        theme["fallback"] = spec["shell"]
        theme["name"] = f"{theme['name']}, {spec['name']}"
    theme["_variant"] = variant
    if theme.get("encoding", "pixels") not in ("pixels", "runs"):
        raise CartThemeError(f"{path}: encoding must be pixels or runs")
    used = {theme["fallback"], *theme["systems"].values(), *theme["media"].values()}
    missing = sorted(used - faces.keys())
    if missing:
        raise CartThemeError(f"{path}: shells without a face: {', '.join(missing)}")
    if set(theme["media"]) != set(MEDIA_KINDS):
        raise CartThemeError(f"{path}: media must map exactly {', '.join(MEDIA_KINDS)}")
    for folder in theme["systems"]:
        if not folder or len(folder.encode()) > 15:
            raise CartThemeError(f"{path}: folder name {folder!r} must be 1-15 bytes")
    theme["_faces"] = faces
    return theme


def shell_names(theme: dict) -> list[str]:
    """Shells the pack carries: only those something maps to, in face order."""
    used = {theme["fallback"], *theme["systems"].values(), *theme["media"].values()}
    return [name for name in theme["_faces"] if name in used]


def face_label_rect(name: str, meta: dict, rgba: bytes) -> tuple[int, int, int, int]:
    w, h = meta["w"], meta["h"]
    lx, ly, lw, lh = meta["label"]
    if all(isinstance(v, int) for v in meta["label"]) and lw > 1 and lh > 1:
        return lx, ly, lw, lh
    if lw <= 1.0 and lh <= 1.0:
        # slot's retro_label_rect: the Look's integer rect over its face size.
        return round(lx * w), round(ly * h), round(lw * w), round(lh * h)
    # Game Boy family: label_size only; find the magenta well.
    xs, ys = [], []
    for i in range(w * h):
        if rgba[i * 4] == 255 and rgba[i * 4 + 1] == 0 and rgba[i * 4 + 2] == 255:
            xs.append(i % w)
            ys.append(i // w)
    if not xs:
        raise CartThemeError(f"{name}: no label well in its face")
    x0, y0 = min(xs), min(ys)
    return x0, y0, max(xs) + 1 - x0, max(ys) + 1 - y0


def text_limits(name: str, label: tuple[int, int, int, int], pad: int, max_lines: int) -> tuple[float, float]:
    """slot's (max_px, max_h) for a generated title card."""
    lh = label[3]
    if name in PORTRAIT:
        room = float(lh - 2 * pad)
        return room / max_lines, room
    return lh / (max_lines * 1.36), math.inf


def rest_y(h: int) -> int:
    if h > CART_H:
        return round((MOUTH_TOP - h) / 2)
    return round((SCREEN_H + CART_H) / 2 - h)


def side_centre_offset(centre_w: int, side_w: int, either_gba: bool, scale: float) -> float:
    gap = CART_W if either_gba else centre_w
    return centre_w / 2 + gap * (1 - (1 + scale) / 2) + side_w * scale / 2


# --------------------------------------------------------------------------
# Font


def load_font(path: pathlib.Path, min_px: int, max_px: int) -> dict[int, dict]:
    """A rasterised atlas (.atlas.gz), or a .py drawing one (atlas(min, max))."""
    if path.suffix == ".py":
        spec = importlib.util.spec_from_file_location(f"cart_font_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sizes = module.atlas(min_px, max_px)
        if sorted(sizes) != list(range(min_px, max_px + 1)):
            raise CartThemeError(f"{path}: font lacks sizes {min_px}..{max_px}")
        return sizes
    raw = gzip.decompress(path.read_bytes())
    sizes: dict[int, dict] = {}
    pos = 0
    while pos < len(raw):
        px, ascent, line = struct.unpack_from("<Hff", raw, pos)
        pos += 10
        glyphs = {}
        for code in range(32, 127):
            adv, xmin, ymin, gw, gh = struct.unpack_from("<fhhHH", raw, pos)
            pos += 12
            cov = raw[pos : pos + gw * gh]
            pos += gw * gh
            glyphs[code] = (adv, xmin, ymin, gw, gh, cov)
        if min_px <= px <= max_px:
            sizes[px] = {"ascent": ascent, "line": line, "glyphs": glyphs}
    if sorted(sizes) != list(range(min_px, max_px + 1)):
        raise CartThemeError(f"{path}: font atlas lacks sizes {min_px}..{max_px}")
    return sizes


def q6(value: float) -> int:
    return int(round(value * 64))


class FontMetrics:
    """The fixed-point metrics the launcher uses (1/64 px), shared with layout."""

    def __init__(self, sizes: dict[int, dict]):
        self.min_px = min(sizes)
        self.max_px = max(sizes)
        self.ascent = {px: q6(s["ascent"]) for px, s in sizes.items()}
        self.line = {px: q6(s["line"]) for px, s in sizes.items()}
        self.glyph = {
            px: {code: (q6(g[0]), g[1], g[2], g[3], g[4], g[5]) for code, g in s["glyphs"].items()
                 if FONT_FIRST <= code <= FONT_LAST}
            for px, s in sizes.items()
        }

    def advance(self, px: int, code: int) -> int:
        return self.glyph[px][glyph_code(code)][0]


def glyph_code(code: int) -> int:
    if 97 <= code <= 122:
        code -= 32
    if code < FONT_FIRST or code > FONT_LAST:
        code = 63  # '?'
    return code


# --------------------------------------------------------------------------
# Text layout (mirrored exactly by the launcher's cart_label_layout)


def short_name(name: str) -> bytes:
    """slot's clean_label: drop (...) and [...] groups and lone dashes."""
    bare, depth = bytearray(), 0
    raw = name.encode("ascii", "replace") if isinstance(name, str) else name
    for ch in raw:
        if ch in b"([":
            depth += 1
        elif ch in b")]":
            depth = max(0, depth - 1)
        elif depth == 0:
            bare.append(ch)
    words = [w for w in bytes(bare).split() if w != b"-"]
    return b" ".join(words) if words else bytes(raw)


def line_width(m: FontMetrics, px: int, line: bytes, tracking: int) -> int:
    if not line:
        return 0
    return sum(m.advance(px, c) for c in line) + tracking * 64 * (len(line) - 1)


def wrap(m: FontMetrics, px: int, words: list[bytes], tracking: int, max_w: int,
         break_words: bool) -> list[bytes]:
    lines: list[bytes] = []
    line = b""
    for word in words:
        parts = [word]
        if break_words and line_width(m, px, word, tracking) > max_w:
            parts, part = [], b""
            for c in word:
                trial = part + bytes((c,))
                if line_width(m, px, trial, tracking) > max_w and len(part) >= 1:
                    parts.append(part)
                    part = bytes((c,))
                else:
                    part = trial
            if part:
                parts.append(part)
        for part in parts:
            joined = part if not line else line + b" " + part
            if not line or line_width(m, px, joined, tracking) <= max_w:
                line = joined
            else:
                lines.append(line)
                line = part
    if line:
        lines.append(line)
    return lines


def layout(m: FontMetrics, text: bytes, label_w: int, max_px_q6: int, max_h_q6: int,
           pad: int, max_lines: int) -> tuple[int, int, list[bytes]]:
    """Return (px, tracking, lines), as slot's text::fit_box at whole pixels.

    max_px and max_h arrive in 1/64 px (max_h 0 means unlimited)."""
    words = text.split()
    max_w = (label_w - 2 * pad) * 64
    # slot steps a float size down by 1.0 from max_px while px > min_px; the
    # atlas holds whole sizes, so try floor(max_px), floor(max_px) - 1, ...
    px = min(m.max_px, max_px_q6 // 64)
    while px > m.min_px:
        tracking = (px * 10 + 50) // 100
        lines = wrap(m, px, words, tracking, max_w, False)
        if (len(lines) <= max_lines
                and all(line_width(m, px, l, tracking) <= max_w for l in lines)
                and (max_h_q6 == 0 or m.line[px] * len(lines) <= max_h_q6)):
            return px, tracking, lines
        px -= 1
    px = m.min_px
    tracking = (px * 10 + 50) // 100
    return px, tracking, wrap(m, px, words, tracking, max_w, True)


# --------------------------------------------------------------------------
# Pack


def erase_logo(rgba: bytearray, w: int, box: list[int], grain: list[int]) -> None:
    """Paint a moulded logo out of a shell face.

    Each column of the box is the straight blend between the plastic just
    above and just below it (smoothed over 9 columns, so the plate's shading
    carries on), plus the grain of a plain patch of plastic, grain = [x, y, w, h], tiled."""
    x0, y0, bw, bh = box

    def px(x: int, y: int) -> tuple[int, ...]:
        o = (y * w + x) * 4
        return tuple(rgba[o : o + 4])

    def smooth(x: int, y: int) -> list[float]:
        cols = [px(min(max(x + d, 0), w - 1), y) for d in range(-4, 5)]
        return [sum(c[i] for c in cols) / 9 for i in range(4)]

    patch = {}
    for x in range(x0, x0 + bw):
        top, bottom = smooth(x, y0 - 1), smooth(x, y0 + bh)
        for y in range(y0, y0 + bh):
            t = (y - y0 + 1) / (bh + 1)
            gx, gy = grain[0] + (x - x0) % grain[2], grain[1] + (y - y0) % grain[3]
            detail = [px(gx, gy)[i] - smooth(gx, gy)[i] for i in range(3)]
            colour = [round(top[i] + (bottom[i] - top[i]) * t + detail[i]) if i < 3 else
                      round(top[i] + (bottom[i] - top[i]) * t) for i in range(4)]
            patch[x, y] = bytes(min(255, max(0, c)) for c in colour)
    for (x, y), colour in patch.items():
        o = (y * w + x) * 4
        rgba[o : o + 4] = colour


def build(theme_id: str, variant: str | None = None) -> tuple[bytes, dict]:
    theme = load(theme_id, variant)
    base = theme["_dir"]
    scale = float(theme["side_scale"])
    paper = tuple(theme["label"]["paper"])
    ink = tuple(theme["label"]["ink"])
    pad = int(theme["label"]["pad"])
    max_lines = int(theme["label"]["max_lines"])
    min_px, max_px = int(theme["label"]["min_px"]), int(theme["label"]["max_px"])

    # Backdrop: the wood, then the slot front band over its bottom.
    if "procedural" in theme:
        wood, bw, bh = theme["_module"].backdrop(), SCREEN_W, SCREEN_H
    else:
        bw, bh, wood = read_png(base / theme["backdrop"])
    if (bw, bh) != (SCREEN_W, SCREEN_H):
        raise CartThemeError("backdrop must be 720x480")
    backdrop = bytearray(SCREEN_W * SCREEN_H * 4)
    over(backdrop, SCREEN_W, 0, 0, wood, bw, bh, (0, 0, SCREEN_W, SCREEN_H))
    if "front" in theme:
        fw, fh, front = read_png(base / theme["front"]["image"])
        over(backdrop, SCREEN_W, 0, int(theme["front"]["y"]), front, fw, fh, (0, 0, SCREEN_W, SCREEN_H))
    for i in range(3, len(backdrop), 4):
        backdrop[i] = 0

    names = shell_names(theme)
    shells = []
    for name in names:
        meta = theme["_faces"][name]
        if "procedural" in theme:
            w, h, rgba, _ = theme["_drawn"][name]
        else:
            derived = theme.get("derived_faces", {}).get(name)
            source = derived["from"] if derived else name
            w, h, rgba = read_png(base / pathlib.Path(theme["faces"]).parent / "faces" / f"{source}.art.png")
            if derived:
                for box in derived["erase"]:
                    erase_logo(rgba, w, box, derived["grain"])
        if (w, h) != (meta["w"], meta["h"]):
            raise CartThemeError(f"{name}: face size does not match faces.json")
        label = face_label_rect(name, meta, rgba)
        lx, ly, lw, lh = label
        face = bytearray(rgba)
        for y in range(ly, ly + lh):
            for x in range(lx, lx + lw):
                o = (y * w + x) * 4
                face[o : o + 4] = bytes((paper[0], paper[1], paper[2], 255))
        side = scale_rgba(face, w, h, scale)
        limits = text_limits(name, label, pad, max_lines)
        shells.append({"name": name, "w": w, "h": h, "label": label, "face": face,
                       "side": side, "limits": limits})

    def cell(shell: dict, position: str) -> dict:
        w, h = shell["w"], shell["h"]
        y_full = rest_y(h)
        lx, ly, lw, lh = shell["label"]
        if position == "centre":
            fx, fy, fw_, fh_, src = round(SCREEN_W / 2 - w / 2), y_full, w, h, shell["face"]
            sl = (lx, ly, lw, lh)
            k = 1.0
        else:
            sw, sh, src = shell["side"]
            centre_w = CART_W if position.endswith("wide") else w
            either_gba = shell["name"] == "gba"
            off = side_centre_offset(centre_w, w, either_gba, scale)
            cx = SCREEN_W / 2 + (off if position.startswith("right") else -off)
            fx, fw_, fh_ = round(cx - sw / 2), sw, sh
            fy = round(y_full + h - h * scale)
            k = scale
            sl = (round(lx * k), round(ly * k), round(lw * k), round(lh * k))
        x0, y0 = max(fx, 0), max(fy, 0)
        x1, y1 = min(fx + fw_, SCREEN_W), min(fy + fh_, MOUTH_TOP)
        canvas = bytearray(backdrop)
        over(canvas, SCREEN_W, fx, fy, src, fw_, fh_, (x0, y0, x1, y1))
        pixels = bytearray()
        for y in range(y0, y1):
            pixels += canvas[(y * SCREEN_W + x0) * 4 : (y * SCREEN_W + x1) * 4]
        full = (fx + sl[0], fy + sl[1], sl[2], sl[3])
        # Text area: the label inset by one pixel on the scaled sides, where
        # resampling softened the paper edge; glyphs never reach it (PAD).
        clip_x0, clip_y0 = max(full[0], x0), max(full[1], y0)
        clip_x1, clip_y1 = min(full[0] + full[2], x1), min(full[1] + full[3], y1)
        max_px_q6 = q6(min(shell["limits"][0], max_px))
        max_h_q6 = 0 if math.isinf(shell["limits"][1]) else q6(shell["limits"][1])
        return {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "pixels": bytes(pixels),
                "label_clip": (clip_x0, clip_y0, max(0, clip_x1 - clip_x0), max(0, clip_y1 - clip_y0)),
                "label_full": full, "scale_q8": round(k * 256),
                "max_px_q6": max_px_q6, "max_h_q6": max_h_q6}

    for shell in shells:
        shell["cells"] = {pos: cell(shell, pos) for pos in CELL_NAMES}

    sizes = load_font(base / theme["font"], min_px, max_px)
    metrics = FontMetrics(sizes)

    # ---- serialise
    blobs = bytearray()

    def put(data: bytes) -> int:
        while len(blobs) % 8:
            blobs.append(0)
        offset = len(blobs)
        blobs.extend(data)
        return offset

    runs = theme.get("encoding", "pixels") == "runs"
    image_fixups: list[int] = []  # blob offsets of row tables to make absolute

    def put_image(pixels: bytes, w: int) -> int:
        """Store raw BGRX rows, or colour runs with a row table (flagged)."""
        if not runs:
            return put(pixels)
        h = len(pixels) // (w * 4) if w else 0
        rows = []
        for y in range(h):
            row = pixels[y * w * 4 : (y + 1) * w * 4]
            out = bytearray()
            count = 0
            x = 0
            while x < w:
                colour = row[x * 4 : x * 4 + 3]
                length = 1
                while x + length < w and length < RUN_MAX and row[(x + length) * 4 : (x + length) * 4 + 3] == colour:
                    length += 1
                out += struct.pack("<I", length << 24 | colour[0] | colour[1] << 8 | colour[2] << 16)
                count += 1
                x += length
            rows.append(struct.pack("<I", count) + bytes(out))
        table = bytearray()
        body = bytearray()
        position = 4 * h
        for row in rows:
            table += struct.pack("<I", position)
            body += row
            position += len(row)
        offset = put(bytes(table) + bytes(body))
        image_fixups.append(offset)
        return offset | RUNS_FLAG

    backdrop_off = put_image(bytes(backdrop), SCREEN_W)
    cell_offsets: dict[tuple[str, str], int] = {}
    seen: dict[bytes, int] = {}
    for shell in shells:
        for pos in CELL_NAMES:
            c = shell["cells"][pos]
            data = c["pixels"]
            digest = hashlib.sha256(data + struct.pack("<I", c["w"])).digest()
            if digest not in seen:
                seen[digest] = put_image(data, c["w"])
            cell_offsets[(shell["name"], pos)] = seen[digest]

    def bgrx(rgb: tuple[int, int, int]) -> int:
        return rgb[2] | rgb[1] << 8 | rgb[0] << 16

    lut = b"".join(
        struct.pack("<I", bgrx(tuple((ink[c] * a + paper[c] * (15 - a) + 7) // 15 for c in range(3))))
        for a in range(16)
    )
    lut_off = put(lut)

    # Font: per size {u16 ascent_q6, u16 line_q6, u32 glyphs_off}; per glyph
    # {u16 adv_q6, i8 xmin, i8 ymin, u8 w, u8 h, u16 pad, u32 cov_off}.
    font_table = bytearray()
    glyph_blob_offsets = {}
    for px in range(min_px, max_px + 1):
        glyph_table = bytearray()
        for code in range(FONT_FIRST, FONT_LAST + 1):
            adv, xmin, ymin, gw, gh, cov = metrics.glyph[px][code]
            packed = bytearray()
            for row in range(gh):
                for col in range(0, gw, 2):
                    hi = (cov[row * gw + col] * 15 + 127) // 255
                    lo = (cov[row * gw + col + 1] * 15 + 127) // 255 if col + 1 < gw else 0
                    packed.append(hi << 4 | lo)
            cov_off = put(bytes(packed)) if packed else 0
            if not (-128 <= xmin <= 127 and -128 <= ymin <= 127 and gw < 256 and gh < 256):
                raise CartThemeError(f"glyph {code} at {px}px does not fit the record")
            glyph_table += struct.pack("<HbbBBHI", adv, xmin, ymin, gw, gh, 0, cov_off)
        glyph_blob_offsets[px] = put(bytes(glyph_table))
        font_table += struct.pack("<HHI", metrics.ascent[px], metrics.line[px], glyph_blob_offsets[px])
    font_off = put(bytes(font_table))

    shell_index = {s["name"]: i for i, s in enumerate(shells)}
    systems = sorted(theme["systems"].items())
    system_table = b"".join(
        folder.encode().ljust(16, b"\0") + struct.pack("<I", shell_index[shell]) for folder, shell in systems
    )
    systems_off = put(system_table)

    shell_table = bytearray()
    for shell in shells:
        rec = bytearray(shell["name"].encode().ljust(16, b"\0"))
        rec += struct.pack("<HH", shell["w"], shell["h"])
        for pos in CELL_NAMES:
            c = shell["cells"][pos]
            rec += struct.pack(
                "<hhHHI hhHH hhHH HH",
                c["x"], c["y"], c["w"], c["h"], 0,
                *c["label_clip"], *c["label_full"],
                c["max_px_q6"], c["max_h_q6"],
            )
        rec += bytes(SHELL_RECORD_BYTES - len(rec))
        shell_table += rec
    shells_off = put(bytes(shell_table))

    # Patch cell pixel offsets (absolute file offsets) in after the header size is known.
    body_base = HEADER_BYTES

    def abs_off(off: int) -> int:
        return (body_base + (off & ~RUNS_FLAG)) | (off & RUNS_FLAG)

    for si, shell in enumerate(shells):
        for ci, pos in enumerate(CELL_NAMES):
            rec_off = shells_off + si * SHELL_RECORD_BYTES + 20 + ci * CELL_RECORD_BYTES + 8
            struct.pack_into("<I", blobs, rec_off, abs_off(cell_offsets[(shell["name"], pos)]))
    for pi, px in enumerate(range(min_px, max_px + 1)):
        struct.pack_into("<I", blobs, font_off + pi * 8 + 4, abs_off(glyph_blob_offsets[px]))
        table = glyph_blob_offsets[px]
        for gi in range(FONT_LAST - FONT_FIRST + 1):
            rec = table + gi * 12 + 8
            (cov,) = struct.unpack_from("<I", blobs, rec)
            if cov:
                struct.pack_into("<I", blobs, rec, abs_off(cov))

    media = [shell_index[theme["media"][k]] for k in MEDIA_KINDS]
    file_size = HEADER_BYTES + len(blobs)
    header = bytearray(HEADER_BYTES)
    header[0:8] = MAGIC
    struct.pack_into(
        "<IIII IIII IIII II II III I",
        header, 8,
        VERSION, HEADER_BYTES, file_size, len(shells),
        abs_off(shells_off), abs_off(systems_off), len(systems), shell_index[theme["fallback"]],
        abs_off(backdrop_off), abs_off(font_off), min_px, max_px,
        abs_off(lut_off), bgrx(paper),
        pad, max_lines,
        *media,
        MOUTH_TOP,
    )
    pack = bytes(header) + bytes(blobs)
    identity = hashlib.sha256(pack).digest()[:16]
    pack = pack[:112] + identity + pack[128:]
    info = {"theme": theme, "shells": shells, "metrics": metrics, "backdrop": bytes(backdrop),
            "paper": paper, "ink": ink, "lut": lut, "pad": pad, "max_lines": max_lines,
            "shell_index": shell_index, "bytes": len(pack)}
    return pack, info


# --------------------------------------------------------------------------
# Reference renderer: what the launcher draws, used for previews and tests.


class Pack:
    """Reads a .birdtheme the way the launcher does (offsets only, no parsing)."""

    def __init__(self, data: bytes):
        if data[:8] != MAGIC:
            raise CartThemeError("not a birdOS cart theme pack")
        (self.version, header_bytes, self.size, self.shell_count, self.shells_off,
         self.systems_off, self.system_count, self.fallback, self.backdrop_off, self.font_off,
         self.min_px, self.max_px, self.lut_off, self.paper, self.pad, self.max_lines,
         m0, m1, m2, self.mouth_top) = struct.unpack_from("<IIII IIII IIII II II III I", data, 8)
        self.media = (m0, m1, m2)
        if self.version != VERSION or header_bytes != HEADER_BYTES or self.size != len(data):
            raise CartThemeError("pack header does not match its file")
        self.data = data
        self.lut = struct.unpack_from("<16I", data, self.lut_off)

    def image(self, offset: int, w: int, h: int) -> bytes:
        """BGRX bytes of a stored image, raw or colour runs."""
        if not offset & RUNS_FLAG:
            return self.data[offset : offset + w * h * 4]
        base = offset & ~RUNS_FLAG
        out = bytearray()
        for y in range(h):
            (row,) = struct.unpack_from("<I", self.data, base + y * 4)
            (count,) = struct.unpack_from("<I", self.data, base + row)
            for i in range(count):
                (run,) = struct.unpack_from("<I", self.data, base + row + 4 + i * 4)
                out += struct.pack("<I", run & 0xFFFFFF) * (run >> 24)
        return bytes(out)

    def backdrop(self) -> bytearray:
        return bytearray(self.image(self.backdrop_off, SCREEN_W, SCREEN_H))

    def shell_for_folder(self, folder: str) -> int:
        key = folder.encode()[:16].ljust(16, b"\0")
        for i in range(self.system_count):
            off = self.systems_off + i * SYSTEM_RECORD_BYTES
            if self.data[off : off + 16] == key:
                return struct.unpack_from("<I", self.data, off + 16)[0]
        return self.fallback

    def shell_name(self, shell: int) -> str:
        off = self.shells_off + shell * SHELL_RECORD_BYTES
        return self.data[off : off + 16].rstrip(b"\0").decode()

    def shell_size(self, shell: int) -> tuple[int, int]:
        return struct.unpack_from("<HH", self.data, self.shells_off + shell * SHELL_RECORD_BYTES + 16)

    def cell(self, shell: int, position: int) -> dict:
        off = self.shells_off + shell * SHELL_RECORD_BYTES + 20 + position * CELL_RECORD_BYTES
        v = struct.unpack_from("<hhHHI hhHH hhHH HH", self.data, off)
        return {"x": v[0], "y": v[1], "w": v[2], "h": v[3], "pixels": v[4],
                "clip": v[5:9], "full": v[9:13], "max_px_q6": v[13], "max_h_q6": v[14]}

    def glyph(self, px: int, code: int) -> tuple[int, int, int, int, int, int]:
        size_off = self.font_off + (px - self.min_px) * 8
        _, _, table = struct.unpack_from("<HHI", self.data, size_off)
        return struct.unpack_from("<HbbBBHI", self.data, table + (glyph_code(code) - FONT_FIRST) * 12)

    def font_line(self, px: int) -> tuple[int, int]:
        return struct.unpack_from("<HH", self.data, self.font_off + (px - self.min_px) * 8)


class PackMetrics(FontMetrics):
    """FontMetrics read back from a pack, so layout uses exactly the stored numbers."""

    def __init__(self, pack: Pack):
        self.min_px, self.max_px = pack.min_px, pack.max_px
        self.ascent, self.line, self.glyph = {}, {}, {}
        for px in range(pack.min_px, pack.max_px + 1):
            self.ascent[px], self.line[px] = pack.font_line(px)
            self.glyph[px] = {c: pack.glyph(px, c) for c in range(FONT_FIRST, FONT_LAST + 1)}

    def advance(self, px: int, code: int) -> int:
        return self.glyph[px][glyph_code(code)][0]


SIDE_SLOTS = {-1: (1, 3), 1: (2, 4)}  # offset -> (uniform cell, wide cell)


def side_cell_index(pack: Pack, centre_shell: int, side_shell: int, offset: int) -> int:
    uniform, wide = SIDE_SLOTS[offset]
    return uniform if pack.shell_size(centre_shell)[0] <= pack.shell_size(side_shell)[0] else wide


def draw_label_text(fb: bytearray, pack: Pack, metrics: PackMetrics, cell: dict, name: str) -> None:
    clip_x, clip_y, clip_w, clip_h = cell["clip"]
    if clip_w == 0 or clip_h == 0:
        return
    full_x, full_y, full_w, full_h = cell["full"]
    text = short_name(name)
    px, tracking, lines = layout(metrics, text, full_w, cell["max_px_q6"], cell["max_h_q6"],
                                 pack.pad, pack.max_lines)
    ascent, line_h = metrics.ascent[px], metrics.line[px]
    baseline = (full_h * 64 - line_h * len(lines)) // 2 + ascent
    for line in lines:
        pen = (full_w * 64 - line_width(metrics, px, line, tracking)) // 2
        for c in line:
            adv, xmin, ymin, gw, gh, _, cov = metrics.glyph[px][glyph_code(c)]
            gx = full_x + (pen + xmin * 64 + 32) // 64
            gy = full_y + (baseline - (gh + ymin) * 64 + 32) // 64
            row_bytes = (gw + 1) // 2
            for row in range(gh):
                y = gy + row
                if y < clip_y or y >= clip_y + clip_h:
                    continue
                for col in range(gw):
                    x = gx + col
                    if x < clip_x or x >= clip_x + clip_w:
                        continue
                    byte = pack.data[cov + row * row_bytes + col // 2]
                    level = byte >> 4 if col % 2 == 0 else byte & 15
                    if level:
                        struct.pack_into("<I", fb, (y * SCREEN_W + x) * 4, pack.lut[level])
            pen += adv + tracking * 64
        baseline += line_h


def blit_cell(fb: bytearray, pack: Pack, cell: dict) -> None:
    pixels = pack.image(cell["pixels"], cell["w"], cell["h"])
    for row in range(cell["h"]):
        src = row * cell["w"] * 4
        dst = ((cell["y"] + row) * SCREEN_W + cell["x"]) * 4
        fb[dst : dst + cell["w"] * 4] = pixels[src : src + cell["w"] * 4]


HEART = (0x36, 0x7F, 0x7F, 0x3E, 0x1C, 0x08)
HEART_INK = 0x00E83A3F


def draw_heart(fb: bytearray, cell: dict) -> None:
    """slot's favourite heart: a 2x pixel heart at the label's top-right."""
    full_x, full_y, full_w, _ = cell["full"]
    clip_x, clip_y, clip_w, clip_h = cell["clip"]
    x0, y0 = full_x + full_w - 14 - 5, full_y + 5
    for row in range(6):
        for col in range(7):
            if not HEART[row] & (0x40 >> col):
                continue
            x, y = x0 + col * 2, y0 + row * 2
            if x < clip_x or y < clip_y or x + 2 > clip_x + clip_w or y + 2 > clip_y + clip_h:
                continue
            for yy in (y, y + 1):
                for xx in (x, x + 1):
                    struct.pack_into("<I", fb, (yy * SCREEN_W + xx) * 4, HEART_INK)


# slot launcher chrome (launcher/slot-launcher.c SLOT_*): the shelf's paper
# name tag and the Settings panel. Paper, ink and font all come from the pack.
SLOT_TAG = (210, 8, 300, 32)
SLOT_TAG_PX = 16
SLOT_PANEL = (180, 56, 360)
SLOT_ROW_H = 44
SLOT_ROW_PX = 18
SLOT_TEXT_INSET = 8
SLOT_SETTINGS = ("INPUT TESTER", "PORTMASTER", "BATTERY", "RELOAD", "REBOOT", "SHUTDOWN")


def fill_rect(fb: bytearray, x: int, y: int, w: int, h: int, colour: int) -> None:
    row = struct.pack("<I", colour) * w
    for yy in range(y, y + h):
        fb[(yy * SCREEN_W + x) * 4 : (yy * SCREEN_W + x + w) * 4] = row


def paper_text(fb: bytearray, pack: Pack, metrics: "PackMetrics", rect, px: int, text: str) -> None:
    x, y, w, h = rect
    fill_rect(fb, x, y, w, h, pack.paper)
    cell = {"clip": rect, "full": rect, "max_px_q6": px * 64, "max_h_q6": 0}
    draw_label_text(fb, pack, metrics, cell, text)


def settings_row_rect(row: int) -> tuple[int, int, int, int]:
    x, y, w = SLOT_PANEL
    return (x + SLOT_TEXT_INSET, y + SLOT_TEXT_INSET + SLOT_ROW_H * (row + 1),
            w - 2 * SLOT_TEXT_INSET, SLOT_ROW_H)


def render_settings(pack: Pack, selection: int) -> bytearray:
    """The slot Settings panel over the backdrop, one row pointed at."""
    fb = pack.backdrop()
    metrics = PackMetrics(pack)
    x, y, w = SLOT_PANEL
    h = SLOT_ROW_H * (len(SLOT_SETTINGS) + 1) + 2 * SLOT_TEXT_INSET
    fill_rect(fb, x - 3, y - 3, w + 6, h + 6, pack.lut[15])
    paper_text(fb, pack, metrics, (x, y, w, h), SLOT_ROW_PX, "")
    paper_text(fb, pack, metrics, (x + SLOT_TEXT_INSET, y + SLOT_TEXT_INSET, w - 2 * SLOT_TEXT_INSET,
                                   SLOT_ROW_H), SLOT_ROW_PX, "SETTINGS")
    fill_rect(fb, x + SLOT_TEXT_INSET, y + SLOT_TEXT_INSET + SLOT_ROW_H - 2, w - 2 * SLOT_TEXT_INSET, 2,
              pack.lut[15])
    for row, name in enumerate(SLOT_SETTINGS):
        text = f"> {name} <" if row == selection else name
        paper_text(fb, pack, metrics, settings_row_rect(row), SLOT_ROW_PX, text)
    return fb


def render_slots(pack: Pack, centre: dict, left: dict | None, right: dict | None,
                 labels=None, title: str | None = None) -> bytearray:
    """Full frame: each slot is {"shell", "name", "favorite", "path"?} or None.

    labels (a cart_labels.Labels) swaps paper and name for a game's label image.
    title, when given, is the slot launcher's shelf name tag."""
    fb = pack.backdrop()
    metrics = PackMetrics(pack)
    for offset, item in ((0, centre), (-1, left), (1, right)):
        if item is None:
            continue
        position = 0 if offset == 0 else side_cell_index(pack, centre["shell"], item["shell"], offset)
        cell = pack.cell(item["shell"], position)
        blit_cell(fb, pack, cell)
        image = None
        if labels is not None and item.get("path"):
            image = labels.image(item["path"], cell["full"][2], cell["full"][3])
        if image is not None:
            import cart_labels
            cart_labels.draw_label_image(fb, labels, cell, image)
        else:
            draw_label_text(fb, pack, metrics, cell, item["name"])
        if item.get("favorite"):
            draw_heart(fb, cell)
    if title is not None:
        paper_text(fb, pack, metrics, SLOT_TAG, SLOT_TAG_PX, title)
    return fb


def render_shelf(pack: Pack, items: list[tuple[str, str]], selection: int) -> bytearray:
    """Full frame for a carousel of (folder, display name) items."""
    n = len(items)

    def slot(index: int) -> dict:
        folder, name = items[index]
        return {"shell": pack.shell_for_folder(folder), "name": name}

    if n == 0:
        return pack.backdrop()
    left = slot((selection - 1) % n) if n > 2 else None
    right = slot((selection + 1) % n) if n > 1 else None
    return render_slots(pack, slot(selection), left, right)
