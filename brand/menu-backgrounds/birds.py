"""The brand's quails (../quail.py) as pixel sprites with light on them. Needs CairoSVG."""
import io
import os
import sys

import cairosvg

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from drawing import INK  # noqa: E402
from quail import FEATHER, FRONT_VIEW, POSES, REST, SETS, SIDE, behind, quail  # noqa: E402,F401 (SIDE is for the scenes)

from pixels import DITHER, H, W, Image, np, rgb, tidy  # noqa: E402

BEHIND = 3
DEEP = '5A1420'
EYE = (12, 9, 16)
FINE = 8  # each pixel is chosen out of 8 by 8


def shades(color, night=0, tint=(60, 40, 110)):
    """Five steps from shadow to light."""
    color, tint = np.array(rgb(color), float), np.array(tint)
    dark, out = color * .42 + tint * .30, []
    for t in (0, .25, .5, .75, 1):
        step = dark + (color - dark) * min(1, t * 1.45) if t < .69 else color + (np.array([255, 246, 214]) - color) * (t - .69) * 1.5
        out.append(step * (1 - night) + tint * night * .55)
    return np.clip(np.array(out), 0, 255).astype(np.uint8)


def sprite(px, mood='rest', color='persimmon', turn=FRONT_VIEW, lx=-.6, ly=-.7, night=0, tint=(60, 40, 110), lift=0, rim=None, **pose):
    """px: height of the bird in pixels. lx, ly: where the light comes from. rim: color of the lit edge."""
    pose = {**REST, **POSES.get(mood, {}), 'turn': turn, **pose}
    inner = behind(pose, SETS[color]) if turn == BEHIND else quail(pose, SETS[color])
    size = round(px * 1.24)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="248" height="248" viewBox="-24 -44 248 248">{inner}</svg>'
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=size * FINE, output_height=size * FINE)
    a = np.array(Image.open(io.BytesIO(png)).convert('RGBA')).astype(int)
    # What each pixel is: 0 nothing, 1 outline, 2 body, 3 bill, 4 the open mouth.
    colors = SETS[color]
    key = np.array([rgb(INK), rgb(colors['body']), rgb(colors['bill']), rgb(DEEP)])
    kind = np.where(a[..., 3] > 128, ((a[..., None, :3] - key) ** 2).sum(-1).argmin(-1) + 1, 0)
    blocks = kind.reshape(size, FINE, size, FINE).swapaxes(1, 2).reshape(size, size, -1)
    count = np.stack([(blocks == n).sum(-1) for n in range(5)], -1)
    count[..., 1] = count[..., 1] * 1.25  # so that a thin line stays
    kind = count.argmax(-1)
    inside = kind > 0
    # Roundness: how far in from the edge, and from which side.
    mass = inside.astype(float)
    soft = mass.copy()
    for _ in range(max(2, int(px / 7))):
        q = np.pad(soft, 1)
        soft = (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:] + q[1:-1, 1:-1]) / 5 * mass
    gy, gx = np.gradient(soft)
    row, column = np.mgrid[0:size, 0:size]
    value = .56 + np.clip((gx * -lx + gy * -ly) * px / 9, -1, 1) * .75 + (.5 - row / size) * .22 + lift
    step = tidy(np.clip(np.floor(value * 5 + DITHER[:size, :size] * .35), 0, 4).astype(int), inside)
    body, bill = shades(colors['body'], night, tint), shades(colors['bill'], night, tint)
    out = np.zeros((size, size, 4), np.uint8)
    out[..., 3] = inside * 255
    out[..., :3] = body[step]
    out[kind == 3, :3] = bill[np.clip(step, 2, 4)][kind == 3]
    out[kind == 4, :3] = rgb(DEEP)
    out[kind == 1, :3] = (body[0] * .45).astype(int)
    if rim:
        edge = np.pad(inside, 1)
        x, y = int(np.sign(lx)), int(np.sign(ly))
        above = ~edge[1 + y:1 + y + size, 1:1 + size] & (lx * (column - size / 2) > -size * .12 * abs(lx))
        out[inside & (~edge[1:1 + size, 1 + x:1 + x + size] | above), :3] = rgb(rim)
    return out


def stare(px, color, feather='rest', eyes='dot', gasp=False, night=0, tint=(60, 40, 110), **light):
    """The front view, looking at you. The face is set on the pixel grid by hand, so it is level and clear when small."""
    s = sprite(px, 'rest', color, FRONT_VIEW, feather=FEATHER[feather], eye=0, night=night, tint=tint, **light)
    u = round(px * 1.24) / 248
    middle, eye_y, bill_y = 125 * u, (125 + 44) * u, (134 + 44) * u
    # Wipe the drawn face with the plain body below it, then set it again.
    left, right = int(middle - 52 * u), int(middle + 52 * u) + 2
    plain = s[int((152 + 44) * u), left:right, :3].copy()
    for y in range(int(eye_y - 11 * u), int(bill_y + 12 * u) + 2):
        s[y, left:right, :3] = np.where((s[y, left:right, 3] > 0)[:, None], plain, s[y, left:right, :3])
    w, h = max(2, round(12 * u)), max(2, round(15 * u))
    top, l, r = round(eye_y - h / 2), round(middle - 45 * u - w / 2), round(middle + 45 * u - w / 2)
    for x in (l, r):
        if eyes == 'flat':
            s[round(eye_y):round(eye_y) + max(1, round(6 * u)), x - 1:x + w + 1, :3] = EYE
        elif eyes == 'big':  # startled: the only eye that shines
            s[top - 1:top + h + 1, x - (w > 3):x + w + (w > 3), :3] = EYE
            s[top - 1:top - 1 + max(1, h // 3), x + w - max(1, w // 3):x + w, :3] = 255
        else:
            s[top:top + h, x:x + w, :3] = EYE
            if w >= 5:
                for a in (top, top + h - 1):
                    for b in (x, x + w - 1):
                        s[a, b, :3] = plain[len(plain) // 2]
    bill = shades(SETS[color]['bill'])
    if gasp:
        n = max(4, round(26 * u))
        n += (n - w) % 2
        x, y = round((l + r + w) / 2 - n / 2), round(bill_y - n * .2)
        s[y:y + n, x:x + n, :3] = bill[3]
        s[y + 1:y + n - 1, x + 1:x + n - 1, :3] = rgb(DEEP)
        s[y, x:x + n, :3] = bill[4]
        return s
    n = max(3, round(23 * u))
    n += (l + r + w - n) % 2
    tall = max(2, round(15 * u))
    x, y = (l + r + w - n) // 2, round(bill_y - tall / 2) + (px < 34)
    s[y:y + tall, x:x + n, :3] = bill[3]
    s[y, x:x + n, :3] = bill[4]
    s[y + tall - 1, x:x + n, :3] = bill[2]
    if n < 7:
        s[y + tall, x:x + n, :3] = shades(SETS[color]['body'])[0]
        return s
    s[y - 1, x + 1:x + n - 1, :3] = s[y + tall, x + 1:x + n - 1, :3] = EYE
    s[y:y + tall, x - 1, :3] = s[y:y + tall, x + n, :3] = EYE
    for a in (y, y + tall - 1):
        s[a, x, :3] = s[a, x + n - 1, :3] = EYE
    return s


def put(picture, s, x, foot, mask=None):
    """x: the middle of the bird. foot: the row its feet stand on."""
    rows, columns = np.nonzero(s[..., 3].any(1))[0], np.nonzero(s[..., 3].any(0))[0]
    x0, y0 = int(round(x - (columns[0] + columns[-1]) / 2)), int(foot - rows[-1])
    for j, i in zip(*np.nonzero(s[..., 3])):
        if 0 <= y0 + j < H and 0 <= x0 + i < W and (mask is None or mask[y0 + j, x0 + i]):
            picture.im[y0 + j, x0 + i] = s[j, i, :3]

