"""Pixel art by numbers: noise, color ramps with tidy clusters, and a height map seen in perspective.

A picture is 360 by 240 pixels, each drawn as 2 by 2 on the handheld's 720 by 480 screen."""
import functools
import math

import numpy as np
from PIL import Image

W, H = 360, 240
yy, xx = np.mgrid[0:H, 0:W]
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
DITHER = (BAYER[yy % 4, xx % 4] + .5) / 16 - .5


def rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def palette(colors):
    return np.array([rgb(c) for c in colors.split()], np.uint8)


def whole(a):
    return np.floor(np.where(np.isfinite(a), a, 0)).astype(int)


@functools.cache
def grid_of(seed):
    return np.random.default_rng(seed).random((256, 256)) * 2 - 1


def noise(x, y, seed=0):
    """Smooth noise at any place, -1 to 1."""
    grid = grid_of(seed)
    xi, yi = whole(x), whole(y)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)

    def at(a, b):
        return grid[b & 255, a & 255]
    return (at(xi, yi) * (1 - fx) + at(xi + 1, yi) * fx) * (1 - fy) + (at(xi, yi + 1) * (1 - fx) + at(xi + 1, yi + 1) * fx) * fy


def fbm(x, y, seed=0, octaves=5):
    total, size, most = 0, 1, 0
    for i in range(octaves):
        total = total + size * noise(x * 2 ** i + i * 17.3, y * 2 ** i + i * 9.1, seed + i)
        most += size
        size *= .5
    return total / most


def tidy(steps, mask=None, rounds=1):
    """A lone pixel joins its neighbors, so shapes read as placed by hand."""
    for _ in range(rounds):
        p = np.pad(steps, 1, mode='edge')
        up, down, left, right = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]
        lone = (steps != up) & (steps != down) & (steps != left) & (steps != right)
        if mask is not None:
            lone &= mask
        steps = np.where(lone, np.where(left == right, left, np.where(up == down, up, left)), steps)
    return steps


class Picture:
    def __init__(self):
        self.im = np.zeros((H, W, 3), np.uint8)

    def ramp(self, mask, value, colors, dither=.3, clean=1):
        """Paints value, 0 to 1, as steps along the colors."""
        colors = palette(colors)
        n = len(colors)
        steps = np.clip(np.floor(np.nan_to_num(value) * n + DITHER * dither), 0, n - 1).astype(int)
        if clean:
            steps = tidy(steps, mask, clean)
        self.im[mask] = colors[steps][mask]

    def fill(self, mask, color):
        self.im[mask] = rgb(color)

    def dot(self, x, y, color):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < W and 0 <= y < H:
            self.im[y, x] = rgb(color)

    def rect(self, x0, y0, x1, y1, color):
        self.im[max(0, int(y0)):max(0, int(y1) + 1), max(0, int(x0)):max(0, int(x1) + 1)] = rgb(color)

    def line(self, x0, y0, x1, y1, color, width=1):
        n = int(max(abs(x1 - x0), abs(y1 - y0), 1))
        for i in range(n + 1):
            for k in range(width):
                self.dot(x0 + (x1 - x0) * i / n + k, y0 + (y1 - y0) * i / n, color)

    def art(self, x, y, rows, key):
        for j, row in enumerate(rows):
            for i, letter in enumerate(row):
                if letter in key:
                    self.dot(x + i, y + j, key[letter])

    def light(self, amount, color, full):
        """Adds light in six dithered steps, never a smooth blur."""
        amount = np.floor(amount * 6 + DITHER + .5) / 6
        self.im = np.clip(self.im + amount[..., None] * np.array(color) * (1 - self.im / full), 0, 255).astype(np.uint8)

    def glow(self, x, y, radius, color, strength, sx=1, sy=1):
        d = np.sqrt(((xx - x) / sx) ** 2 + ((yy - y) / sy) ** 2) / radius
        a = np.clip(1 - d, 0, 1) ** 1.5 * strength
        a = np.clip(np.floor(a * 7 + DITHER + .5) / 7, 0, 1)
        self.im = np.clip(self.im + a[..., None] * np.array(rgb(color)) * (1 - self.im / 330.), 0, 255).astype(np.uint8)

    def finish(self, colors):
        """The picture at screen size, in no more than these colors."""
        colors = palette(colors)
        far = ((self.im[:, :, None, :].astype(int) - colors.astype(int)) ** 2).sum(-1)
        return Image.fromarray(colors[far.argmin(-1)]).resize((W * 2, H * 2), Image.NEAREST)


def sky(picture, colors, y0, y1, wobble=0):
    value = np.clip((yy + wobble - y0) / (y1 - y0), 0, .9999)
    picture.ramp(np.ones((H, W), bool), value, colors, 1.0, 0)


def view(ground, eye, horizon, fov, near, far):
    """Looks along x over a height map, one unit a cell. For every pixel: depth, map x, map y. NaN is sky."""
    n = ground.shape[0]
    ex, ey, ez = eye
    f = W / 2 / math.tan(fov / 2)
    depth = np.full((H, W), np.nan)
    map_x, map_y = depth.copy(), depth.copy()
    side = (np.arange(W) - W / 2 + .5) / f
    low = np.full(W, H)
    rows = np.arange(H)[:, None]

    def height(x, y):
        x, y = np.clip(x, 0, n - 1.001), np.clip(y, 0, n - 1.001)
        i, j = x.astype(int), y.astype(int)
        a, b = x - i, y - j
        return (ground[j, i] * (1 - a) + ground[j, i + 1] * a) * (1 - b) + (ground[j + 1, i] * (1 - a) + ground[j + 1, i + 1] * a) * b
    z = near
    while z < far:
        x, y = np.full(W, ex + z), ey + side * z
        top = np.clip(np.ceil(horizon + (ez - height(x, y)) * f / z), 0, H).astype(int)
        ok = (top < low) & (x > 0) & (x < n - 1) & (y > 0) & (y < n - 1)
        if ok.any():
            r, c = np.nonzero((rows >= top) & (rows < low) & ok)
            depth[r, c], map_x[r, c], map_y[r, c] = z, x[c], y[c]
            low = np.where(ok, top, low)
        z += max(.35, z * .0028)
    return depth, map_x, map_y


def sample(values, x, y):
    n = values.shape[0]
    return values[np.clip(np.nan_to_num(y), 0, n - 1).astype(int), np.clip(np.nan_to_num(x), 0, n - 1).astype(int)]


def sunlight(ground, around, up):
    gy, gx = np.gradient(ground)
    lx, ly, lz = math.cos(around) * math.cos(up), math.sin(around) * math.cos(up), math.sin(up)
    return (-gx * lx - gy * ly + lz) / np.sqrt(gx * gx + gy * gy + 1)
