#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Phoebe's paintings: David Revoy's Pepper&Carrot artworks (CC BY 4.0), cropped
to the menu's right side and faded into its night. The art is not in this
repository; this fetches it from the author's own site and checks every byte.

    make-art.py OUT [--cache DIR]    write OUT/first.phb and OUT/art.phb

A .phb file is "PHB1", a u32 count, then count pictures of 420x480 as 4x4 blocks
of two RGB565 colours and sixteen 2-bit picks (what bird-art.h draws)."""
import hashlib
import struct
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

BASE = "https://www.peppercarrot.com/0_sources/0ther/artworks/low-res/"
W, H = 420, 480
NIGHT = (23, 10, 46)
# The nine Home roots in order: file, what of its width to centre on, SHA-256.
ART = (
    ("2021-10-10_Pepper", 0.50, "play"),
    ("2025-03-21_A-Dreamer-s-Lake", 0.55, "listen"),
    ("2025-03-26_Enchanted-Pages", 0.45, "read"),
    ("2024-11-11_Light-in-the-Darkness", 0.76, "watch"),
    ("2022-12-02_Spell-of-Gravity", 0.52, "create"),
    ("2016-11-14_vertical-cover-book-two_screen", 0.50, "tools"),
    ("2020-03-04_Dawn", 0.62, "recent"),
    ("2022-03-02_In-Bloom", 0.45, "manage"),
    ("2022-06-30_Asleep", 0.50, "quit"),
)


def fetch(name, cache):
    path = cache / f"{name}_by-David-Revoy.jpg"
    if not path.exists():
        request = urllib.request.Request(BASE + path.name, headers={"User-Agent": "theme-build"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            path.write_bytes(reply.read())
    sums = dict(line.split()[::-1] for line in (Path(__file__).with_name("art.sha256")).read_text().splitlines())
    if hashlib.sha256(path.read_bytes()).hexdigest() != sums[path.name]:
        sys.exit(f"{path.name} is not the picture this theme was made from")
    return path


def picture(path, centre):
    image = Image.open(path).convert("RGB")
    scale = max(W / image.width, H / image.height)
    image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    left = min(max(round(image.width * centre - W / 2), 0), image.width - W)
    top = (image.height - H) // 3
    pixels = np.asarray(image.crop((left, top, left + W, top + H)), np.float32)
    x = np.arange(W, dtype=np.float32)
    fade = np.clip(x / 150.0, 0, 1)
    fade = (fade * fade * (3 - 2 * fade))[None, :, None]
    low = np.clip((np.arange(H, dtype=np.float32) - 410) / 70.0, 0, 1)[:, None, None] * 0.55
    pixels = pixels * fade * (1 - low) + np.array(NIGHT, np.float32) * (1 - fade * (1 - low))
    return pixels


def blocks(pixels):
    """Endpoints along each block's main axis, refined once by least squares."""
    b = pixels.reshape(H // 4, 4, W // 4, 4, 3).swapaxes(1, 2).reshape(-1, 16, 3).astype(np.float64)
    mean = b.mean(1, keepdims=True)
    d = b - mean
    cov = d.swapaxes(1, 2) @ d
    axis = np.ones((len(b), 3))
    for _ in range(8):
        axis = np.einsum("nij,nj->ni", cov, axis)
        axis /= np.linalg.norm(axis, axis=1, keepdims=True) + 1e-12
    along = np.einsum("nki,ni->nk", d, axis)
    a = mean[:, 0] + axis * along.max(1)[:, None]
    c = mean[:, 0] + axis * along.min(1)[:, None]
    shares = np.array([0, 1, 1 / 3, 2 / 3])

    def pick(a, c):
        four = a[:, None] + (c - a)[:, None] * shares[None, :, None]
        return ((b[:, :, None] - four[:, None]) ** 2).sum(3).argmin(2)

    t = shares[pick(a, c)]
    aa, cc, ac = ((1 - t) ** 2).sum(1), (t ** 2).sum(1), (t * (1 - t)).sum(1)
    det = aa * cc - ac * ac
    ra, rc = ((1 - t)[:, :, None] * b).sum(1), (t[:, :, None] * b).sum(1)
    good = det > 1e-3
    safe = np.where(good, det, 1)[:, None]
    a = np.where(good[:, None], (ra * cc[:, None] - rc * ac[:, None]) / safe, a)
    c = np.where(good[:, None], (rc * aa[:, None] - ra * ac[:, None]) / safe, c)

    def pack(v):
        q = np.clip(np.rint(v * [31 / 255, 63 / 255, 31 / 255]), 0, [31, 63, 31]).astype(np.uint32)
        word = q[:, 0] << 11 | q[:, 1] << 5 | q[:, 2]
        back = np.stack([(q[:, 0] * 527 + 23) >> 6, (q[:, 1] * 259 + 33) >> 6, (q[:, 2] * 527 + 23) >> 6], 1)
        return word, back.astype(np.float64)

    (w0, a), (w1, c) = pack(a), pack(c)
    picks = pick(a, c)
    bits = (picks.astype(np.uint64) << (2 * np.arange(16, dtype=np.uint64))).sum(1).astype(np.uint32)
    out = np.empty(len(b), dtype=[("c0", "<u2"), ("c1", "<u2"), ("bits", "<u4")])
    out["c0"], out["c1"], out["bits"] = w0, w1, bits
    return out.tobytes()


def main():
    out = Path(sys.argv[1])
    cache = Path(sys.argv[3]) if sys.argv[2:3] == ["--cache"] else out / "art-cache"
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    bodies = [blocks(picture(fetch(name, cache), centre)) for name, centre, _ in ART]
    (out / "first.phb").write_bytes(struct.pack("<4sI", b"PHB1", 1) + bodies[0])
    (out / "art.phb").write_bytes(struct.pack("<4sI", b"PHB1", len(bodies)) + b"".join(bodies))


if __name__ == "__main__":
    main()
