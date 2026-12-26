#!/usr/bin/env python3
"""Pictures for a flock look, drawn at build time and packed small: a palette of
up to 255 colours (premultiplied ARGB, 0 is clear) and runs of (length, colour),
a byte each. launcher/flock/sprite.h unpacks them. Used by tools/*/parts.py."""


def pack(prefix, name, image, colours_most=255):
    """The C for one picture, and the bytes it takes in the program."""
    alpha = image.getchannel("A")
    image = image.copy()
    image.putalpha(alpha.point(lambda a: 0 if a < 8 else 255 if a > 248 else a))
    small = image.quantize(colors=colours_most, method=2, dither=0)
    pal = small.getpalette("RGBA")
    index, colours = bytearray(), [0]
    seen = {0: 0}
    for v in small.tobytes():
        r, g, b, a = pal[4 * v:4 * v + 4]
        word = 0 if not a else a << 24 | (r * a // 255) << 16 | (g * a // 255) << 8 | b * a // 255
        if word not in seen:
            seen[word] = len(colours)
            colours.append(word)
        index.append(seen[word])
    runs, at = bytearray(), 0
    while at < len(index):
        n = 1
        while n < 255 and at + n < len(index) and index[at + n] == index[at]:
            n += 1
        runs += bytes((n, index[at]))
        at += n
    full = f"{prefix}_{name}"
    lines = [f"static const u32 {full}_pal[{len(colours)}] = {{"]
    lines += ["    " + ",".join(f"0x{c:x}U" for c in colours[i:i + 10]) + "," for i in range(0, len(colours), 10)]
    lines.append(f"}};\nstatic const u8 {full}_runs[{len(runs)}] = {{")
    lines += ["    " + ",".join(map(str, runs[i:i + 32])) + "," for i in range(0, len(runs), 32)]
    lines.append(f"}};\nstatic const struct fk_sprite {full} = {{{image.width}, {image.height}, "
                 f"{full}_pal, {full}_runs, {len(runs)}U}};")
    return "\n".join(lines), 4 * len(colours) + len(runs)


def header(script, prefix, pictures, extra="", few=None):
    """pictures: [(name, image)], `few` {name: colours} for those that need less.
    The whole header."""
    out, total = [f"/* Made by {script}: change it there. */", extra], 0
    for name, image in pictures:
        text, size = pack(prefix, name, image, (few or {}).get(name, 255))
        out.append(text)
        total += size
    out.insert(1, f"/* {total} bytes of pictures. */")
    return "\n".join(x for x in out if x) + "\n"
