#!/usr/bin/env python3
"""The N64 renderers do what the graphics programs of the games do with their less usual commands.

    python3 tools/cloud/check-n64-commands.py TREE CORE.so [--renderers gln64,...] [--pictures FOLDER]

Most games came with a program Nintendo wrote, and a few with one that differs in a command
or two. A renderer that takes it for the ordinary one draws the wrong thing there: what lies
outside the picture, the near or the far shape of an object, a light. Here a cartridge of our
own names each program the way the games do and uses those commands. What has to be on the
screen follows from what the command is for, so no renderer is the measure. No game is needed.

One thing here is as on the handheld: its graphics driver divides a corner by W before the chip cuts off
what reaches behind the camera, so a corner with W = 0 is no place at all and its triangle is lost.
A computer's driver cuts first. DIVIDES makes it lose such corners too.

TREE and how to build it: tools/cloud/check-n64-microcodes.py. Needs a C compiler and OpenGL's headers.
"""
import argparse
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


sprites, microcodes = beside("sprites"), beside("microcodes")
RED, GREEN, BLUE, YELLOW, PINK = sprites.RED, sprites.GREEN, sprites.BLUE, sprites.YELLOW, sprites.PINK
BACK = sprites.BACK
PLAIN = b"RSP Gfx ucode F3DEX       fifo 2.08  Yoshitaka Yasumoto 1999 Nintendo."
SHADE, TEXTURE = 0xFFFE793C, 0xFFFCF87C                     # the corners' colour; the texture with the corners' alpha
SOLID, CLEAR = 0x0F0A4000, 0x00504340                       # how a pixel goes over the one before it
SMOOTH = 0x200004

DIVIDES = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
typedef void (*Any)(void);
static Any next(const char *name)
{
    static Any (*get)(const char *);
    if (!get)
        get = (Any (*)(const char *))dlsym(RTLD_NEXT, "eglGetProcAddress");
    return get(name);
}
void glShaderSource(unsigned shader, int count, const char *const *parts, const int *lengths)
{
    size_t room = 1;
    for (int k = 0; k < count; k++)
        room += lengths && lengths[k] >= 0 ? (size_t)lengths[k] : strlen(parts[k]);
    char *text = calloc(room + 200, 1), *end;
    for (int k = 0; k < count; k++)
        strncat(text, parts[k], lengths && lengths[k] >= 0 ? (size_t)lengths[k] : strlen(parts[k]));
    if (strstr(text, "gl_Position") && (end = strrchr(text, '}')))
        strcpy(end, "if (gl_Position.w == 0.0) gl_Position = vec4(0.0, 0.0, 0.0, -1.0); }\n");
    ((void (*)(unsigned, int, const char *const *, const int *))next("glShaderSource"))(shader, 1, (const char *const *)&text, 0);
    free(text);
}
Any eglGetProcAddress(const char *name)
{
    return strcmp(name, "glShaderSource") ? next(name) : (Any)glShaderSource;
}
"""


class Scene(sprites.Scene):
    """Shapes at places of the screen: a corner's x and y are pixels from its middle."""

    def __init__(self, at, name=PLAIN, total=None, old=False, adds=None):
        super().__init__(at, 2)
        self.name, self.total, self.old, self.adds = name, total, old, adds
        cmd = self.cmd = self.list.raw
        self.lens = self.matrix(0, 0)
        cmd(0xE7000000)
        self.pixels(SHADE)
        cmd(0xFC000000 | 0xFFFFFF, SHADE)
        self.lights = 0
        if old:
            self.unit = self.keep(at.matrix([[float(a == b) for a in range(4)] for b in range(4)]))
            cmd(0x03800010, self.view())
            cmd(0x01030040, self.lens)
            cmd(0x01020040, self.unit)
            cmd(0xB6000000, 0xFFFFFFFF)
            cmd(0xB7000000, 0x204)
        else:
            self.unit = self.keep(at.matrix([[float(a == b) for a in range(4)] for b in range(4)]))
            cmd(0xDC080008, self.view())
            cmd(0xDA380000 | 7, self.lens)                  # the lens, loaded
            cmd(0xDA380000 | 3, self.unit)                  # the place, loaded
            self.mode(SMOOTH)

    def view(self):
        return self.keep(struct.pack(">8h", 640, 480, 0x1FF, 0, 640, 480, 0x1FF, 0))

    def matrix(self, x, y):
        """Moved by so many pixels. 160 of its units are half a screen, sideways and up."""
        return self.keep(self.at.matrix([[1, 0, 0, 0], [0, 4 / 3, 0, 0], [0, 0, 1, 0], [x, -y * 4 / 3, 0, 160]]))

    def pixels(self, combine, over=SOLID, deep=True):
        """@deep: a texture gets smaller with the distance, as in all but flat scenes."""
        self.cmd(0xE7000000)
        self.cmd(0xEF000000 | (1 << 19 if deep else 0) | 6 << 9, over)
        self.cmd(0xFCFFFFFF, combine)

    def mode(self, flags):
        self.cmd(0xD9000000, flags)

    def corners(self, x, y, w, h, color, first=0, depth=0, inside=None, alpha=255):
        """Four corners into the console's memory for them, from number @first."""
        across, down = inside or (0, 0)
        data = b"".join(struct.pack(">hhhHhh4B", cx - 160, 120 - cy, depth, 0, s << 5, t << 5, *(part & 0xFF for part in color), alpha)
                        for cx, cy, s, t in ((x, y, 0, 0), (x + w, y, across, 0), (x + w, y + h, across, down), (x, y + h, 0, down)))
        place = self.keep(data)
        if self.old == "0.95":
            self.cmd(0x04000000 | first * 2 << 16 | 4 << 10 | 63, place)
        elif self.old:
            self.cmd(0x04000000 | (3 << 4 | first) << 16 | 64, place)
        else:
            self.cmd(0x01000000 | 4 << 12 | (first + 4) * 2, place)

    def fill(self, first=0):
        """The two triangles between four corners."""
        a, b, c, d = (first + k for k in range(4))
        if self.old == "0.95":
            self.cmd(0xB1000000 | a * 2 << 16 | b * 2 << 8 | c * 2, a * 2 << 16 | c * 2 << 8 | d * 2)
        elif self.old:
            self.cmd(0xBF000000, a * 10 << 16 | b * 10 << 8 | c * 10)
            self.cmd(0xBF000000, a * 10 << 16 | c * 10 << 8 | d * 10)
        else:
            self.cmd(0x06000000 | a * 2 << 16 | b * 2 << 8 | c * 2, a * 2 << 16 | c * 2 << 8 | d * 2)

    def shape(self, x, y, w, h, color, **more):
        self.corners(x, y, w, h, color, **more)
        self.fill(more.get("first", 0))

    def other(self, draw):
        """A list of its own, and the address of it."""
        mine, self.list = self.list, sprites.List(2)
        self.cmd = self.list.raw
        draw()
        self.cmd(0xB8000000 if self.old else 0xDF000000)
        place = self.keep(self.list.bytes())
        self.list, self.cmd = mine, mine.raw
        return place

    def call(self, place):
        self.cmd(0x06000000 if self.old else 0xDE000000, place)

    def light(self, number, data):
        """Into the place of a light. The first two are the directions a reflection is seen from."""
        self.cmd(0xDC000000 | (len(data) - 1 & 0xF8) << 16 | number * 24 // 8 << 8 | 10, self.keep(data))

    def shine(self, count=0):
        """No light but the one that is everywhere, white, and corners that carry a direction."""
        for number in range(count, count + 1):
            self.light(2 + number, struct.pack(">4B4B4b4x", 255, 255, 255, 0, 255, 255, 255, 0, 0, 0, 0, 0))
        self.cmd(0xDB020000, count * 24)

    def paint(self, image, width, height, across, down):
        """The texture, and how much of it one step of a corner's place takes."""
        cmd = self.cmd
        cmd(0xE7000000)
        cmd(0xFD000000 | 2 << 19 | width - 1, image)
        cmd(0xF5000000 | 2 << 19, 7 << 24)
        cmd(0xE6000000)
        cmd(0xF3000000, 7 << 24 | width * height - 1 << 12 | (2048 + width // 4 - 1) // (width // 4))
        cmd(0xE7000000)
        cmd(0xF5000000 | 2 << 19 | width // 4 << 9, 2 << 18 | 5 << 14 | 2 << 8 | 5 << 4)
        cmd(0xF2000000, width - 1 << 14 | height - 1 << 2)
        cmd(0xD7000002, across << 16 | down)

    def finish(self):
        if self.old:
            self.list.version = 1                           # whose lists end with another number
        memory = super().finish()
        memory[self.at.UCODE] = microcodes.program(self.total) if self.total else bytes(0x1000)
        if self.adds:                                       # a program known by what its first 1984 bytes add up to; run, it only stops
            each, more = divmod(self.adds - 0x0D, 1980)
            memory[self.at.UCODE] = (b"\0\0\0\x0D" + bytes([each + 1] * more + [each] * (1980 - more))).ljust(0x1000, b"\0")
        memory[self.at.UDATA] = (b"\0" * 0x40 + self.name + b"\0").ljust(0x800, b"\0")
        return memory


def hidden(scene):
    """A list says: leave the rest out when these corners are all beside the picture."""
    def part(first, last, x, color):
        def draw():
            if scene.old:
                scene.cmd(0xBE000000 | first * 40, (last + 1) * 40)
            else:
                scene.cmd(0x03000000 | first * 2, last * 2)
            scene.shape(x, 100, 32, 32, color, first=8)
        return scene.other(draw)

    scene.corners(400, 0, 40, 40, RED)
    scene.call(part(0, 3, 16, RED))
    scene.want(16, 100, 32, 32, BACK, "a list whose corners are all to the right")
    scene.corners(100, 0, 40, 40, RED, first=4)
    scene.call(part(4, 7, 64, GREEN))
    scene.want(64, 100, 32, 32, GREEN, "a list whose corners are in the picture")
    scene.corners(300, 0, 200, 40, RED)
    scene.corners(400, 0, 40, 40, RED, first=3)
    scene.call(part(0, 5, 112, BLUE))
    scene.want(112, 100, 32, 32, BLUE, "a list of which only the first corner is in the picture")


def by_distance(scene):
    """The Zelda games: another list for what is nearer than a distance."""
    at = scene.at
    lens = scene.keep(at.matrix([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, .5, 1], [0, 0, 0, 0]]))
    for x, far, color, what in ((16, 100, GREEN, "something near"), (64, 900, RED, "something far")):
        near = scene.other(lambda: scene.shape(x, 40, 32, 32, GREEN))
        def choose():
            scene.cmd(0xDA380000 | 7, lens)
            scene.corners(160, 120, 4, 4, RED, first=8, depth=far)
            scene.cmd(0xDA380000 | 7, scene.lens)
            scene.cmd(0xE1000000, near)
            scene.cmd(0x04000000 | 8 * 5 << 12 | 8 * 2, 400)
            scene.shape(x, 40, 32, 32, RED)
        scene.call(scene.other(choose))
        scene.want(x, 40, 32, 32, color, what)


def moved(scene):
    """Two numbers of a matrix set by themselves, the whole part and then the fraction."""
    scene.shape(100, 40, 32, 32, RED)
    scene.want(100, 40, 32, 32, RED, "a shape")
    for x, y, color in ((-40.5, 20.25, GREEN), (60.75, -10.5, BLUE)):
        fixed = [round(v * 65536) & 0xFFFFFFFF for v in (x, -y * 4 / 3)]
        scene.cmd(0xDB000000 | 0x18, fixed[0] >> 16 << 16 | fixed[1] >> 16)
        scene.cmd(0xDB000000 | 0x38, (fixed[0] & 0xFFFF) << 16 | fixed[1] & 0xFFFF)
        scene.shape(100, 40, 32, 32, color)
        scene.want(round(100 + x), round(40 + y), 32, 32, color, f"the shape moved by {x} and {y}")


def aside(scene, shown=False):
    """A small picture beside the screen, as games draw a shadow or a mirror, in the midst of the large one."""
    small, high = scene.keep(bytes(32 * 32 * 2)), 2 << 19
    if not shown:
        scene.shape(100, 40, 32, 32, RED)
        scene.want(100, 40, 32, 32, RED, "a shape from before the small picture")
    cmd = scene.cmd
    cmd(0xE7000000)
    cmd(0xFF000000 | high | 31, small)
    cmd(0xED000000, 32 * 4 << 12 | 32 * 4)
    cmd(0xEF000000 | 3 << 20)
    for color, first, last in (((0, 0, 0), 0, 31), (GREEN, 8, 23)):
        cmd(0xF7000000, sprites.texel(color) << 16 | sprites.texel(color))
        cmd(0xF6000000 | last * 4 << 12 | last * 4, first * 4 << 12 | first * 4)
        cmd(0xE7000000)
    cmd(0xFF000000 | high | scene.at.WIDTH - 1, scene.at.FB)
    cmd(0xED000000, 1280 << 12 | 960)
    scene.pixels(SHADE)
    scene.shape(150, 40, 32, 32, BLUE)
    # GLideN64 leaves the first four columns black, as a console does
    scene.want(4, 0, 28, 32, BACK, "the place where the small picture would lie on the screen")
    scene.want(150, 40, 32, 32, BLUE, "a shape from after it")
    if shown:
        scene.pixels(TEXTURE)
        scene.paint(small, 32, 32, 0xFFFF, 0xFFFF)
        scene.shape(200, 100, 32, 32, RED, inside=(32, 32))
        scene.want(208, 108, 16, 16, GREEN, "the small picture as a texture")


def shown(scene):
    """The same as a texture on a shape: so a shadow gets onto the ground."""
    aside(scene, True)


def figure(scene):
    """Shapes in small pictures of the three kinds the chip draws to, each then laid on the screen."""
    cmd, at = scene.cmd, scene.at
    scene.shape(20, 40, 32, 32, RED)
    scene.want(20, 40, 32, 32, RED, "a shape from before the small pictures")
    for number, (kind, bits, color, seen, what) in enumerate((
            (0, 2, GREEN, GREEN, "a colour in two bytes"), (0, 3, YELLOW, YELLOW, "a colour in four bytes"),
            (4, 1, sprites.GREY, sprites.GREY, "a byte of light"))):
        small, place = scene.keep(bytes(32 * 32 * 4)), kind << 21 | bits << 19
        cmd(0xE7000000)
        cmd(0xFF000000 | place | 31, small)
        cmd(0xED000000, 32 * 4 << 12 | 32 * 4)
        cmd(0xEF000000 | 3 << 20)
        cmd(0xF7000000, 0)
        cmd(0xF6000000 | 31 * 4 << 12 | 31 * 4, 0)
        cmd(0xDC080008, scene.keep(struct.pack(">8h", 64, 64, 0x1FF, 0, 64, 64, 0x1FF, 0)))
        scene.pixels(SHADE)
        scene.shape(80, 60, 160, 120, color)                # a half of the picture each way
        cmd(0xE7000000)
        cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, at.FB)
        cmd(0xED000000, 1280 << 12 | 960)
        cmd(0xDC080008, scene.view())
        scene.pixels(TEXTURE)
        cmd(0xFCFFFFFF, 0xFFFCF279)                         # the texture with its own alpha
        cmd(0xFD000000 | place | 31, small)
        line = (32 << min(bits, 2) >> 1) // 8
        cmd(0xF5000000 | place | line << 9, 7 << 24)
        cmd(0xE6000000)
        cmd(0xF4000000, 7 << 24 | 31 * 4 << 12 | 31 * 4)
        cmd(0xE7000000)
        cmd(0xF5000000 | place | line << 9, 2 << 18 | 5 << 14 | 2 << 8 | 5 << 4)
        cmd(0xF2000000, 31 << 14 | 31 << 2)
        cmd(0xD7000002, 0xFFFFFFFF)
        x = 80 + 60 * number
        scene.shape(x, 100, 32, 32, BLUE, inside=(32, 32))
        scene.want(x + 8, 108, 16, 16, seen, f"the figure, {what}")
        scene.want(x, 100, 32, 8, (0, 0, 0), f"what is around it, {what}")
        if bits == 2:
            scene.pixels(TEXTURE, CLEAR)
            cmd(0xFCFFFFFF, 0xFFFCF279)
            scene.shape(x, 160, 32, 32, BLUE, inside=(32, 32))
            scene.want(x + 8, 168, 16, 16, seen, "the figure cut out")
            scene.want(x, 160, 32, 8, BACK, "nothing around the figure cut out")
        cmd(0xD7000000)


def screen(scene):
    """The picture drawn so far, taken as a texture: a screen in the scene, or the picture behind a pause menu."""
    cmd, at = scene.cmd, scene.at
    scene.shape(100, 40, 32, 32, RED)
    scene.want(100, 40, 32, 32, RED, "a shape")
    cmd(0xE7000000)
    cmd(0xFD000000 | 2 << 19 | at.WIDTH - 1, at.FB)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 7 << 24)
    cmd(0xE6000000)
    cmd(0xF4000000 | 100 * 4 << 12 | 40 * 4, 7 << 24 | 131 * 4 << 12 | 71 * 4)
    cmd(0xE7000000)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 2 << 18 | 5 << 14 | 2 << 8 | 5 << 4)
    cmd(0xF2000000, 31 << 14 | 31 << 2)
    cmd(0xD7000002, 0xFFFFFFFF)
    scene.pixels(TEXTURE)
    scene.shape(200, 120, 32, 32, BLUE, inside=(32, 32))
    scene.want(200, 120, 32, 32, RED, "the same place of the screen as a texture")


def wide(scene):
    """A picture as wide as the screen that is never shown: what stands still behind a pause menu."""
    cmd, at = scene.cmd, scene.at
    place = 0x300000

    def whole(address, color):
        cmd(0xE7000000)
        cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, address)
        cmd(0xE3000A01, 3 << 20)
        cmd(0xF7000000, color)
        cmd(0xF6000000 | (at.WIDTH - 1) * 4 << 12 | (at.HEIGHT - 1) * 4)
        cmd(0xE7000000)
        cmd(0xE3000A01, 0)
    whole(place, 0x00010001)
    scene.shape(100, 40, 32, 32, RED)
    whole(at.FB, 0x00010001)
    cmd(0xFD000000 | 2 << 19 | at.WIDTH - 1, place)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 7 << 24)
    cmd(0xE6000000)
    cmd(0xF4000000 | 100 * 4 << 12 | 40 * 4, 7 << 24 | 131 * 4 << 12 | 71 * 4)
    cmd(0xE7000000)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 2 << 18 | 5 << 14 | 2 << 8 | 5 << 4)
    cmd(0xF2000000, 31 << 14 | 31 << 2)
    cmd(0xD7000002, 0xFFFFFFFF)
    scene.pixels(TEXTURE)
    scene.shape(200, 120, 32, 32, BLUE, inside=(32, 32))
    scene.want(200, 120, 32, 32, RED, "the hidden picture as a texture")
    scene.want(100, 40, 32, 32, (0, 0, 0), "the screen where the hidden picture has its shape")


def deep(scene):
    """Mario Tennis: the memory for depth holds a picture for a while, then depth again."""
    cmd, at = scene.cmd, scene.at
    place = at.FB + 0x80000

    def fill(color):
        cmd(0xE3000A01, 3 << 20)
        cmd(0xF7000000, color)
        cmd(0xF6000000 | (at.WIDTH - 1) * 4 << 12 | (at.HEIGHT - 1) * 4)
        cmd(0xE7000000)
        cmd(0xE3000A01, 0)

    scene.shape(100, 40, 32, 32, RED)
    cmd(0xE7000000)
    cmd(0xFE000000, place)
    cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, place)
    fill(0x00010001)
    scene.shape(160, 40, 32, 32, GREEN)
    cmd(0xE7000000)
    cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, at.FB)
    cmd(0xFD000000 | 2 << 19 | at.WIDTH - 1, place)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 7 << 24)
    cmd(0xE6000000)
    cmd(0xF4000000 | 160 * 4 << 12 | 40 * 4, 7 << 24 | 191 * 4 << 12 | 71 * 4)
    cmd(0xE7000000)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 2 << 18 | 5 << 14 | 2 << 8 | 5 << 4)
    cmd(0xF2000000, 31 << 14 | 31 << 2)
    cmd(0xD7000002, 0xFFFFFFFF)
    scene.pixels(TEXTURE)
    scene.shape(200, 120, 32, 32, BLUE, inside=(32, 32))
    scene.want(100, 40, 32, 32, RED, "the shape drawn before")
    scene.want(160, 40, 32, 32, BACK, "the screen where the picture has its shape")
    scene.want(200, 120, 32, 32, GREEN, "the picture as a texture")


def wiped(scene):
    """A fill that leaves out what a console never shows, as in Ogre Battle 64: nothing may stay there."""
    cmd = scene.cmd

    def fill(color, right, bottom):
        cmd(0xF7000000, color)
        cmd(0xF6000000 | right * 4 << 12 | bottom * 4)
        cmd(0xE7000000)

    cmd(0xE7000000)
    cmd(0xE3000A01, 3 << 20)
    fill(0xF801F801, 319, 239)                              # red everywhere
    cmd(0xED000000, 319 * 4 << 12 | 239 * 4)
    fill(0x00010001, 319, 239)                              # black, but for a column and a row
    fill(0xF801F801, 99, 99)                                # and a red corner, which wipes nothing else
    cmd(0xED000000, 1280 << 12 | 960)
    scene.want(4, 0, 92, 96, RED, "a corner filled")
    scene.want(104, 0, 216, 240, (0, 0, 0), "the rest")
    scene.want(317, 0, 5, 240, (0, 0, 0), "the last column")    # which starts two pixels further in
    scene.want(0, 237, 320, 5, (0, 0, 0), "the last row")


def forced(scene):
    """A matrix used in place of the two multiplied, and back to those."""
    other = scene.matrix(48, 0)
    scene.cmd(0xDC380000 | 0x0E, other)
    scene.cmd(0xDB0C0000, 0x10000)
    scene.shape(16, 40, 32, 32, RED)
    scene.want(64, 40, 32, 32, RED, "a shape with the matrix forced")
    scene.cmd(0xDB0C0000, 0)
    scene.shape(16, 40, 32, 32, GREEN)
    scene.want(16, 40, 32, 32, GREEN, "the shape with its own again")


def multiplied(scene):
    """Kirby 64: the game says when the two are multiplied."""
    scene.cmd(0xDC380000 | 0x0E, scene.matrix(48, 0))
    scene.cmd(0xDB0C0000, 0x10000)
    scene.shape(16, 40, 32, 32, RED)
    scene.want(64, 40, 32, 32, RED, "a shape with the matrix forced")
    scene.cmd(0xD5000001)
    scene.shape(16, 40, 32, 32, GREEN)
    scene.want(16, 40, 32, 32, GREEN, "the shape after the game had them multiplied")


def both_sides(scene):
    """Neither the front nor the back of a triangle is to be seen."""
    scene.shape(16, 40, 32, 32, GREEN)
    scene.want(16, 40, 32, 32, GREEN, "a shape")
    scene.mode(SMOOTH | 0x600)
    scene.shape(64, 40, 32, 32, RED)
    scene.want(64, 40, 32, 32, BACK, "a shape with both sides hidden")
    scene.shape(144, 40, -32, 32, RED)
    scene.want(112, 40, 32, 32, BACK, "the same seen from behind")
    scene.mode(SMOOTH | 0x400)
    scene.shape(160, 40, 32, 32, BLUE)
    scene.shape(240, 40, -32, 32, BLUE)
    scene.want(160, 40, 32, 32, BACK, "a shape seen from behind, with that side hidden")
    scene.want(208, 40, 32, 32, BLUE, "one seen from the front")


def mirrored(scene):
    """What a polished surface shows lies where its side faces: left on the left."""
    scene.paint(sprites.patches(scene, 32, 32, 4, 1, [RED, GREEN, BLUE, YELLOW], "colour"), 32, 32, 0x07C0, 0x07C0)
    scene.pixels(TEXTURE)
    scene.light(0, struct.pack(">8x4b4x", 127, 0, 0, 0))
    scene.light(1, struct.pack(">8x4b4x", 0, 127, 0, 0))
    scene.shine()
    # The place in the texture goes from 0, facing left, to 1, facing right.
    for flags, how in ((0x40000, "round"), (0xC0000, "evenly")):
        y = 40 if how == "round" else 100
        scene.mode(SMOOTH | 0x20000 | flags)
        for x, side, color, what in ((16, (-120, 0, 40), RED, "far left"), (64, (-40, 0, 120), GREEN, "left"),
                                     (112, (40, 0, 120), BLUE, "right"), (160, (120, 0, 40), YELLOW, "far right")):
            scene.shape(x, y, 32, 32, side)
            scene.want(x, y, 32, 32, color, f"spread {how}, a side that faces {what}")


def textured(scene):
    """How much of a texture one step of a corner's place takes."""
    image = sprites.patches(scene, 32, 32, 2, 2, [RED, GREEN, BLUE, YELLOW], "colour")
    scene.paint(image, 32, 32, 0x8000, 0x4000)
    scene.pixels(TEXTURE)
    scene.shape(16, 40, 64, 64, RED, inside=(64, 128))
    for field, color in enumerate((RED, GREEN, BLUE, YELLOW)):
        scene.want(16 + field % 2 * 32, 40 + field // 2 * 32, 32, 32, color, f"field {field + 1}, half across and a quarter down")
    scene.cmd(0xD7000002, 0x4000 << 16 | 0x8000)
    scene.shape(96, 40, 64, 64, RED, inside=(128, 64))
    for field, color in enumerate((RED, GREEN, BLUE, YELLOW)):
        scene.want(96 + field % 2 * 32, 40 + field // 2 * 32, 32, 32, color, f"field {field + 1}, a quarter across and half down")
    # Without depth the drawing chip reads half of it.
    scene.pixels(TEXTURE, deep=False)
    scene.shape(176, 40, 64, 64, RED, inside=(256, 128))
    for field, color in enumerate((RED, GREEN, BLUE, YELLOW)):
        scene.want(176 + field % 2 * 32, 40 + field // 2 * 32, 32, 32, color, f"field {field + 1}, without depth")


def shining(scene):
    """F-Zero X: how clear a corner is comes from a table, by how much it faces a light."""
    scene.paint(sprites.patches(scene, 32, 32, 2, 1, [RED, BLUE], "colour"), 32, 32, 0xFFFF, 0xFFFF)
    scene.pixels(TEXTURE, CLEAR)
    scene.shine()
    scene.light(1, struct.pack(">8x4h", 0, 0, 0x100, 0))
    table = scene.keep(bytes(255 if place >= 128 + 32 else 0 for place in range(256)))
    scene.cmd(0xD6000000, table)
    scene.mode(SMOOTH | 0x20000 | 0x40000)
    scene.shape(16, 40, 64, 32, (0, 0, 120), inside=(32, 32))
    scene.want(16, 40, 32, 32, RED, "the left of a sign that faces the light")
    scene.want(48, 40, 32, 32, BLUE, "the right of it")
    scene.shape(96, 40, 64, 32, (0, 0, -120), inside=(32, 32))
    scene.want(96, 40, 64, 32, BACK, "a sign that faces away")


def near_lights(scene):
    """Turok 2 and South Park: a light at a place, which reaches so far."""
    scene.shape(16, 40, 32, 32, BLUE)
    scene.want(16, 40, 32, 32, BLUE, "a shape without the light")
    # Where it is, its colour, how far it shines, and how much brighter each step nearer.
    scene.cmd(0xDC080000 | 24 * 4 // 8 << 8 | 10,
              scene.keep(struct.pack(">3h4Bh2H", 80 - 160, (120 - 56) * 4 // 3, 0, 248, 0, 0, 0, 32000, 2, 0)))
    scene.mode(SMOOTH | 0x80)
    scene.shape(64, 40, 32, 32, BLUE)
    scene.want(64, 40, 32, 32, (242, 64, 248), "a blue shape in a red light")


def foggy(scene):
    """Hybrid Heaven: a floor that reaches under the camera. The console cuts it off in front of the camera and
    works out the fog there, so the corners behind the camera must not count as far away."""
    near, far = 32, 1024
    lens = scene.keep(scene.at.matrix([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, (far + near) / (far - near), 1],
                                       [0, 0, -2 * far * near / (far - near), 0]]))
    scene.cmd(0xDA380000 | 7, lens)
    scene.cmd(0xF8000000, int.from_bytes(bytes(RED) + b"\xFF", "big"))
    scene.cmd(0xE7000000)
    scene.cmd(0xEF000000 | 1 << 20 | 6 << 9, 3 << 30 | 2 << 26 | SOLID & 0x33330000 | SOLID & 0xFFFF)
    scene.mode(SMOOTH | 0x10000)
    scene.cmd(0xDB080000, 1280 << 16 | -1024 & 0xFFFF)      # none up to 0.8 of the depth, all of it at the end
    for number, corners in enumerate((
            [(-600, -64, -200), (600, -64, -200), (600, -64, 240), (-600, -64, 240)],
            [(-500, 667, 1010), (500, 667, 1010), (500, 167, 1010), (-500, 167, 1010)])):
        place = scene.keep(b"".join(struct.pack(">hhhHhh4B", *corner, 0, 0, 0, *GREEN, 255) for corner in corners))
        scene.cmd(0x01000000 | 4 << 12 | (number * 4 + 4) * 2, place)
        scene.fill(number * 4)
    scene.want(100, 160, 120, 30, GREEN, "a floor under the camera, at some distance")
    scene.want(100, 200, 120, 34, GREEN, "the same floor at the feet")
    scene.want(90, 45, 140, 50, RED, "a wall at the end, all fog")


def haze(scene):
    """BattleTanx - Global Assault: fog only over the last two hundredths of the depth. Its two numbers are so large
    that the end is far from all fog if they aren't taken in the same measure."""
    scene.cmd(0xDA380000 | 7, scene.keep(scene.at.matrix([[1, 0, 0, 0], [0, 4 / 3, 0, 0], [0, 0, 1, 0], [0, 0, 0, 160]])))
    scene.cmd(0xF8000000, int.from_bytes(bytes(RED) + b"\xFF", "big"))
    scene.cmd(0xE7000000)
    scene.cmd(0xEF000000 | 1 << 20 | 6 << 9, 3 << 30 | 2 << 26 | SOLID & 0x33330000 | SOLID & 0xFFFF)
    scene.mode(SMOOTH | 0x10000)
    scene.cmd(0xDB080000, 25600 << 16 | -25344 & 0xFFFF)
    scene.shape(16, 40, 64, 64, GREEN, depth=158)           # 158 of 160
    scene.shape(128, 40, 64, 64, GREEN, depth=159)
    scene.shape(240, 40, 64, 64, GREEN, depth=160)
    scene.want(16, 40, 64, 64, GREEN, "a shape before the haze")
    scene.want(128, 40, 64, 64, tuple(r * 96 // 255 + g * 159 // 255 for r, g in zip(RED, GREEN)), "one within the haze")
    scene.want(240, 40, 64, 64, RED, "one at the end, all haze")


def dots(scene):
    """BattleTanx - Global Assault: a sign's frame, one dot wide, in a texture whose see-through colour is violet. Laid
    out one dot of the texture for each of the picture, the console mixes no dots, though the game asks for smooth
    textures. Beside it a tile out of a sheet of two, whose neighbour must not show either (Choro Q 64 2)."""
    cmd = scene.cmd
    grey, dark = (0x42, 0x42, 0x42), (0x18, 0x10, 0x20)

    def load(kind, image, across, down, line, tile, palette=0):
        """Four bits a dot are loaded as if they were eight, half as many."""
        cmd(0xFD000000 | kind | across - 1, image)
        cmd(0xF5000000 | kind | line << 9, 7 << 24)
        cmd(0xE6000000)
        cmd(0xF4000000, 7 << 24 | (across - 1) * 4 << 12 | (down - 1) * 4)
        cmd(0xE7000000)
        cmd(0xF5000000 | tile | line << 9, palette << 20 | 2 << 18 | 2 << 8)

    def rectangle(x, y, w, h, s=0):
        cmd(0xF2000000, (s + w - 1) * 4 << 12 | (h - 1) * 4)
        cmd(0xE4000000 | (x + w) * 4 << 12 | (y + h) * 4, x * 4 << 12 | y * 4)
        cmd(0xE1000000, s * 32 << 16)
        cmd(0xF1000000, 0x04000400)

    ring = [[x in (2, 13) and 2 <= y <= 13 or y in (2, 13) and 2 <= x <= 13 for x in range(16)] for y in range(16)]
    cmd(0xE7000000)
    cmd(0xEF000000 | 2 << 14 | 2 << 12 | 6 << 9, 0x00504240)
    cmd(0xFCFFFFFF, 0xFFFCF279)
    cmd(0xFD100000, scene.keep(struct.pack(">16H", 0xF83E, sprites.texel(grey), *[0xF83E] * 14)))
    cmd(0xE8000000)
    cmd(0xF50001F0, 7 << 24)
    cmd(0xE6000000)
    cmd(0xF0000000, 7 << 24 | 15 << 14)
    cmd(0xE7000000)
    load(2 << 21 | 1 << 19, scene.keep(bytes(row[x] << 4 | row[x + 1] for row in ring for x in range(0, 16, 2))), 8, 16, 1, 2 << 21, 15)
    rectangle(40, 40, 16, 16)
    cmd(0xE7000000)
    cmd(0xEF000000 | 2 << 12 | 6 << 9, SOLID)
    sheet = scene.keep(b"".join(struct.pack(">H", sprites.texel(dark if x < 16 or y in (0, 15) else GREEN)) for y in range(16) for x in range(32)))
    load(2 << 19, sheet, 32, 16, 8, 2 << 19)
    rectangle(80, 40, 16, 16, s=16)
    scene.dots = [(40 + x, 40 + y, grey if ring[y][x] else BACK, "a frame") for y in range(16) for x in range(16)] + [
        (80 + x, 40 + y, dark if y in (0, 15) else GREEN, "a tile") for y in range(16) for x in range(16)]


def wrong_dots(frame, wanted):
    """Every dot of the console's picture is four of ours, all of its colour."""
    off = {}
    for x, y, color, what in wanted:
        seen = [frame[(row * 640 + column) * 4:(row * 640 + column) * 4 + 3][::-1] for row in (y * 2, y * 2 + 1) for column in (x * 2, x * 2 + 1)]
        off.setdefault(what, []).append(any(abs(a - b) > 12 for pixel in seen for a, b in zip(pixel, color)))
    return [f"{what} ({sum(bad)} of {len(bad)} dots wrong)" for what, bad in off.items() if any(bad)]


def twice(scene):
    """A texture that ends after it was laid out twice: again, or mirrored if and only if the game says so."""
    cmd = scene.cmd
    image = sprites.patches(scene, 16, 16, 2, 2, [RED, GREEN, BLUE, YELLOW], "colour")
    cmd(0xE7000000)
    cmd(0xEF000000 | 6 << 9, SOLID)
    cmd(0xFCFFFFFF, 0xFFFCF279)
    for number, (across, down, mirror_s, mirror_t) in enumerate(((2, 1, 0, 0), (1, 2, 0, 0), (2, 1, 1, 0), (1, 2, 0, 1), (2, 2, 0, 1), (3, 1, 0, 0))):
        x, y = 16 + number % 4 * 72, 40 + number // 4 * 60
        cmd(0xFD000000 | 2 << 19 | 15, image)
        cmd(0xF5000000 | 2 << 19 | 4 << 9, 7 << 24)
        cmd(0xE6000000)
        cmd(0xF4000000, 7 << 24 | 15 * 4 << 12 | 15 * 4)
        cmd(0xE7000000)
        cmd(0xF5000000 | 2 << 19 | 4 << 9, (2 | mirror_t) << 18 | 4 << 14 | (2 | mirror_s) << 8 | 4 << 4)
        cmd(0xF2000000, (across * 16 - 1) * 4 << 12 | (down * 16 - 1) * 4)
        cmd(0xE4000000 | (x + across * 16) * 4 << 12 | (y + down * 16) * 4, x * 4 << 12 | y * 4)
        cmd(0xE1000000)
        cmd(0xF1000000, 0x04000400)
        for row in range(down * 2):
            for column in range(across * 2):
                right = column % 2 ^ (mirror_s and column // 2 % 2)
                low = row % 2 ^ (mirror_t and row // 2 % 2)
                scene.want(x + column * 8, y + row * 8, 8, 8, (RED, GREEN, BLUE, YELLOW)[low * 2 + right],
                           f"{across} across and {down} down{', mirrored' if mirror_s or mirror_t else ''}, field {column + 1} {row + 1}")


def turned(scene):
    """ISS 2000 draws the right and lower sides of a box with the left and upper ones: a mirrored texture that would only
    repeat after 1024 dots, and places near the end of that. The texture itself is far smaller."""
    cmd = scene.cmd
    for number, (wide, high, line) in enumerate(((64, 24, 4), (80, 8, 5))):
        fields = [RED, GREEN, BLUE, YELLOW, PINK]
        image = scene.keep(bytes((x // 16 + 1) * 17 if y < 8 else 0x66 for y in range(high) for x in range(0, wide, 2)))
        palette = scene.keep(struct.pack(">16H", *map(sprites.texel, [BACK, *fields, sprites.GREY] + [BACK] * 9)))
        for copy in (0, 1):
            cmd(0xE7000000)
            cmd(0xEF000000 | (2 << 20 if copy else 0) | 2 << 14 | 2 << 12 | 6 << 9, 1 if copy else 0x00504240)
            cmd(0xFCFFFFFF, 0xFFFCF279)
            for first, second in ((0xFD100000, palette), (0xE8000000, 0), (0xF5000100, 7 << 24), (0xE6000000, 0),
                                  (0xF0000000, 7 << 24 | 15 << 14), (0xE7000000, 0), (0xFD500000, image),
                                  (0xF5500000, 7 << 24 | 1 << 18 | 9 << 14 | 1 << 8 | 9 << 4), (0xE6000000, 0),
                                  (0xF3000000, 7 << 24 | (wide * high // 4 - 1) << 12 | (2048 + line - 1) // line), (0xE7000000, 0),
                                  (0xF5400000 | line << 9, 1 << 18 | 9 << 14 | 1 << 8 | 9 << 4),
                                  (0xF2000000, (wide - 1) * 4 << 12 | (high - 1) * 4)):
                cmd(first, second)
            for place, (left, colour) in enumerate(((0, RED), (16, GREEN), (48, YELLOW), (1008, RED), (992, GREEN), (960, YELLOW))):
                x, y = 16 + place * 24 + copy * 152, 32 + number * 64
                for low, top in enumerate((0, 1016)):
                    if low and copy:
                        continue
                    end = 1 if copy else 0
                    cmd(0xE4000000 | (x + 16 - end) * 4 << 12 | (y + low * 24 + 8 - end) * 4, x * 4 << 12 | y * 4 + low * 96)
                    cmd(0xE1000000, left * 32 << 16 | top * 32)
                    cmd(0xF1000000, 0x10000400 if copy else 0x04000400)
                    scene.want(x, y + low * 24, 16, 8, colour,
                               f"{wide} dots wide, place {left} across and {top} down" + (", copied" if copy else ""))


def words(scene):
    """GoldenEye: a second command sets a word, here where a part of the memory begins."""
    scene.cmd(0xBD000000 | 5 << 2 << 8 | 6, 0x200000)
    place = scene.keep(b"".join(struct.pack(">hhhHhh4B", x - 160, 120 - y, 0, 0, 0, 0, *GREEN, 255)
                                for x, y in ((16, 40), (48, 40), (48, 72), (16, 72), (64, 40), (96, 40), (96, 72), (64, 72))))
    scene.cmd(0x04700080, 5 << 24 | place - 0x200000)
    scene.cmd(0xB1002200 | 0x5566 & 0, 0)
    triangles = ((0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7))
    scene.cmd(0xB1000000 | sum(c << 4 * k for k, (a, b, c) in enumerate(triangles)),
              sum((a | b << 4) << 8 * k for k, (a, b, c) in enumerate(triangles)))
    scene.want(16, 40, 32, 32, GREEN, "a shape from there")
    scene.want(64, 40, 32, 32, GREEN, "the second one of the four triangles")


def named(text):
    return b"RSP Gfx ucode " + text + b" Yoshitaka Yasumoto Nintendo."


OLD = b"RSP SW Version: 2.0D, 04-01-96"
def blend(scene):
    """A round blend: the hole is drawn into the memory for depth, as "near", then black goes over all that is
    "far". The hole itself is not to be seen."""
    cmd, at = scene.cmd, scene.at
    place = at.FB + 0x80000
    scene.shape(40, 40, 240, 160, GREEN)
    cmd(0xE7000000)
    cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, place)
    cmd(0xE3000A01, 3 << 20)
    cmd(0xF7000000, 0xFFFCFFFC)
    cmd(0xF6000000 | (at.WIDTH - 1) * 4 << 12 | (at.HEIGHT - 1) * 4)
    cmd(0xE7000000)
    cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, at.FB)
    cmd(0xFE000000, place)
    cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, place)
    cmd(0xEF000000 | 1 << 19 | 6 << 9, 0x00552078)
    scene.mode(SMOOTH | 1)
    scene.shape(100, 80, 80, 80, RED)
    cmd(0xE7000000)
    cmd(0xFF000000 | 2 << 19 | at.WIDTH - 1, at.FB)
    cmd(0xEF000000 | 1 << 19 | 6 << 9, 0x00552478 | 4)
    cmd(0xEE000000, 0xFFFC0000)
    cmd(0xFA000000, 0xFF)
    cmd(0xFCFFFFFF, 0xFFFDF6FB)
    cmd(0xF6000000 | (at.WIDTH - 1) * 4 << 12 | (at.HEIGHT - 1) * 4)
    scene.want(100, 80, 80, 80, GREEN, "the scene in the hole")
    scene.want(40, 40, 60, 160, (0, 0, 0), "beside the hole")
    scene.pixels(SHADE)
    scene.mode(SMOOTH)
    scene.shape(200, 100, 32, 32, BLUE)
    scene.want(200, 100, 32, 32, BLUE, "a shape from after it")


def horizon(scene):
    """A sky of one triangle from the horizon up without an end: its third corner has W = 0."""
    at, cmd = scene.at, scene.cmd
    cmd(0xDA380000 | 7, scene.keep(at.matrix([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1.0145, 1], [0, 0, -1.007, 0]])))
    corners = ((-139, 5, 35, GREEN), (139, 5, 35, GREEN), (0, 2, 0, GREEN), (-139, -25, 35, BLUE), (139, -25, 35, BLUE), (0, -2, 0, BLUE))
    cmd(0x01000000 | 6 << 12 | 6 * 2, scene.keep(b"".join(
        struct.pack(">hhhHhh4B", x, y, z, 0, 0, 0, *(part & 0xFF for part in color), 255) for x, y, z, color in corners)))
    cmd(0x06000000 | 0 << 16 | 2 << 8 | 4, 6 << 16 | 8 << 8 | 10)
    scene.want(0, 8, 320, 92, GREEN, "the sky")
    scene.want(0, 106, 320, 96, BACK, "between sky and ground")
    scene.want(0, 209, 320, 24, BLUE, "the ground")


def rim(scene):
    """A drawing area without the first and the last column and the last row, which the video chip hides."""
    scene.cmd(0xE7000000)
    scene.cmd(0xED000000 | 1 * 4 << 12, 319 * 4 << 12 | 239 * 4)
    scene.shape(0, 0, 400, 300, GREEN)
    scene.dots = [(0, y, GREEN, "the first column") for y in range(0, 240, 8)] + [
        (319, y, GREEN, "the last column") for y in range(0, 240, 8)] + [(x, 239, GREEN, "the last row") for x in range(0, 320, 8)]


SCENES = {
    "corners beside the picture": (hidden, {}),
    "corners beside the picture, in Fast3D's numbers": (hidden, {"name": OLD, "old": True}),
    "corners beside the picture, Mario Kart 64": (hidden, {"name": OLD, "old": "0.95", "total": 0x0ACE4C3F}),
    "a list by distance, Zelda": (by_distance, {"name": named(b"F3DZEX.NoN  fifo 2.06H")}),
    "numbers of a matrix": (moved, {}),
    "a matrix forced": (forced, {}),
    "a small picture beside the screen": (aside, {}),
    "a small picture as a texture": (shown, {}),
    "shapes in small pictures": (figure, {}),
    "the screen as a texture": (screen, {}),
    "a hidden picture as wide as the screen": (wide, {}),
    "a picture in the memory for depth": (deep, {}),
    "a wipe but for the last column and row": (wiped, {}),
    "matrices multiplied by command": (multiplied, {"name": named(b"F3DEX.NoN   fifo 2.04H")}),
    "both sides hidden": (both_sides, {}),
    "a texture, wider and higher": (textured, {}),
    "reflections": (mirrored, {}),
    "a table of light, F-Zero X": (shining, {"name": named(b"F3DFLX.Rej  fifo 2.04H")}),
    "lights at a place, Turok 2": (near_lights, {"total": 0xE44DF568}),
    "fog on a floor under the camera, Hybrid Heaven": (foggy, {}),
    "haze over the last bit of the depth, BattleTanx": (haze, {}),
    "a rectangle dot for dot, BattleTanx": (dots, {}),
    "a texture laid out twice, ISS 2000": (twice, {}),
    "a texture mirrored after 512 dots, ISS 2000": (turned, {}),
    "a sky without an end, Vigilante 8": (horizon, {}),
    "a hole drawn into the depth, Snowboard Kids 2": (blend, {}),
    "a drawing area without the rim, GoldenEye": (rim, {}),
    "Nintendo's F3DEX 2.06, Harvest Moon 64": (mirrored, {"name": named(b"F3DEX       fifo 2.06 "), "adds": 0x28B9E}),
    "words, GoldenEye": (words, {"name": b"RSP SW Version: 2.0G, 09-30-96", "old": True, "total": 0x302BCA09}),
}


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--renderers", default="gln64")
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at
    at.UCODE, at.UDATA = 0x280000, 0x281000

    host, core = str((word.tree / "lrhost_gl").resolve()), str(word.core.resolve())
    wrong = 0
    with tempfile.TemporaryDirectory() as temporary:
        Path(temporary, "sys").mkdir()
        Path(temporary, "divides.c").write_text(DIVIDES)
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-o", f"{temporary}/divides.so", f"{temporary}/divides.c", "-ldl"],
                       check=True)
        for renderer in word.renderers.split(","):
            for name, (draw, how) in SCENES.items():
                scene = Scene(at, **how)
                draw(scene)
                cartridge = f"{temporary}/scene.z64"
                at.cartridge(cartridge, False, "BIRD COMMANDS", areas=scene.finish())
                # GLideN64 as it is when nobody chose otherwise
                try:
                    frame = at.run(host, core, cartridge, temporary, "opengl", renderer,
                                   env_extra={"LD_PRELOAD": f"{temporary}/divides.so"},
                                   options=["parallel-n64-gliden64-EnableFBEmulation=True"])
                except subprocess.TimeoutExpired:
                    wrong += 1
                    print(f"WRONG {renderer}, {name}: it stands still")
                    continue
                if word.pictures:
                    microcodes.save(frame, word.pictures / f"{renderer}-{name.replace(' ', '-').replace(',', '')}.png")
                bad = sprites.compare(frame, scene.wanted) + wrong_dots(frame, getattr(scene, "dots", []))
                wrong += bool(bad)
                print(f"{'WRONG' if bad else 'ok   '} {renderer}, {name}" + (": " + "; ".join(bad) if bad else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
