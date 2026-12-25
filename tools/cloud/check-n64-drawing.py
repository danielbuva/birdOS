#!/usr/bin/env python3
"""The N64 renderers mix, cut and lay pixels over each other as the console's drawing chip does.

    python3 tools/cloud/check-n64-drawing.py TREE CORE.so [--renderers gln64,...] [--only fog,...]
                                             [--grids 2] [--exact EXACT.so] [--pictures FOLDER]

What the other checks draw follows from what a command is for. Here nobody writes down what
should come out: 48 shapes a picture, each with settings picked at random from what games use,
drawn once by the renderer and once by Angrylion, which works the chip out bit by bit. A
group varies one part of the chip and leaves the rest plain, so a fault names itself. In the
last, "mixed", everything varies and only what changed from one shape to the next is sent, as
games do. "carried on" changes one to three things from shape to shape and finds what a renderer
wrongly keeps, or wrongly thinks unchanged.

A cell is wrong when over 5% of its pixels are far from every neighbour of the same place in
the exact picture. The edges of shapes may lie half a pixel off.

TREE and how to build it: tools/cloud/check-n64-microcodes.py, but with HAVE_THR_AL=1 for the
exact core, from the start: a core half built without it answers with another renderer, which this
notices. Angrylion has no licence file: it is a witness on this computer and never shipped.
CORE.so is the core to check, without it. Four pictures at a time need 8 GB.
"""
import argparse
import hashlib
import importlib.util
import os
import random
import struct
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


commands = beside("commands")
CELL, ACROSS, DOWN = 40, 8, 6
DEPTHS = 0x180000                                           # where the depth of each pixel lies
RGBA, CI, IA, I = 0, 2, 3, 4
KINDS = [(RGBA, 2), (RGBA, 3), (CI, 0), (CI, 1), (IA, 0), (IA, 1), (IA, 2), (I, 0), (I, 1)]
SHAPES = ("tri", "tri", "tri", "rect", "flip")

# The chip mixes (a - b) * c + d, for colour and alpha, once or twice. The number of each
# source by its place in the formula; -1 where it can't stand.
SOURCES = {  # colour a, b, c, d; alpha a, b, d; alpha c
    "last": (0, 0, 0, 0, 0, -1), "tex0": (1, 1, 1, 1, 1, 1), "tex1": (2, 2, 2, 2, 2, 2),
    "prim": (3, 3, 3, 3, 3, 3), "shade": (4, 4, 4, 4, 4, 4), "env": (5, 5, 5, 5, 5, 5),
    "1": (6, -1, -1, 6, 6, -1), "0": (15, 15, 31, 7, 7, 7), "lod": (-1, -1, 14, -1, -1, 6),
    "detail": (-1, -1, 13, -1, -1, 0),
    "tex0.a": (-1, -1, 8, -1, -1, -1), "tex1.a": (-1, -1, 9, -1, -1, -1), "prim.a": (-1, -1, 10, -1, -1, -1),
    "shade.a": (-1, -1, 11, -1, -1, -1), "env.a": (-1, -1, 12, -1, -1, -1)}
KEYS = {"k4": (-1, 7, -1, -1, -1, -1), "k5": (-1, -1, 15, -1, -1, -1), "middle": (-1, 6, -1, -1, -1, -1),
        "scale": (-1, -1, 6, -1, -1, -1)}  # only the group "keys" draws with them
TEXTURED = ("tex0", "0", "shade", "0"), ("0", "0", "0", "1")
PASSED = ("0", "0", "0", "last")

# How a pixel goes over the one behind it: flags, and P * A + M * B with the numbers of each
AA, READ, SAVE, WRAP, FULL, CC, CUT, COVER, FORCE = 8, 0x40, 0x300, 0x100, 0x200, 0x80, 0x1000, 0x2000, 0x4000
OVER = {
    "opaque": (FORCE, (0, 3, 0, 2)), "opaque aa": (AA | READ | COVER, (0, 0, 1, 1)),
    "through": (READ | FULL | FORCE, (0, 0, 1, 0)), "through aa": (AA | READ | WRAP | CC | FORCE, (0, 0, 1, 0)),
    "edge": (AA | CUT | COVER | FORCE, (0, 3, 0, 2)), "edge aa": (AA | READ | CUT | COVER, (0, 0, 1, 1)),
    "cloud": (READ | SAVE | FORCE, (0, 0, 1, 0)), "add": (READ | SAVE | FORCE, (0, 1, 1, 2)),
    "add alpha": (READ | FULL | FORCE, (0, 0, 1, 2)), "shade over": (READ | FULL | FORCE, (0, 2, 1, 0)),
    "colour": (FORCE, (2, 3, 2, 2)), "none set": (0, (0, 0, 0, 0))}
FIRST = {"pass": (0, 3, 0, 2), "fog by corner": (3, 2, 0, 0), "fog": (3, 1, 0, 0)}


def formula(dice, alpha, second=False, two=False):
    """One of the forms games use: d, a * c, a * c + d, or b to a by c."""
    places = (4, 4, 5, 4) if alpha else (0, 1, 2, 3)
    names = [[name for name, numbers in SOURCES.items() if numbers[place] >= 0 and name != "last" and
              (two or not name.startswith("tex1"))] for place in places]
    some = [[name for name in place if name != "0"] for place in names]
    kind = dice.choice(("flat", "times", "times", "mix", "mix", "add", "any"))
    a = b = c = d = "0"
    if kind == "any":
        a, b, c, d = (dice.choice(place) for place in names)
    elif kind == "flat":
        d = dice.choice(names[3])
    else:
        a, c = dice.choice(some[0]), dice.choice(some[2])
        if kind == "mix":
            b = d = dice.choice(some[1] if not alpha else [name for name in some[1] if name != "1"])
        elif kind == "add":
            d = dice.choice(some[3])
    if second:
        where = dice.choice("acd")
        if where == "a":
            a = "last"
        elif where == "d":
            d = "last"
        elif not alpha:
            c = "last"
        else:
            return PASSED
    return a, b, c, d


def combine(rgb0, alpha0, rgb1, alpha1):
    a0, b0, c0, d0, a1, b1, c1, d1 = ((SOURCES.get(name) or KEYS[name])[place] for rgb in (rgb0, rgb1) for place, name in enumerate(rgb))
    e0, f0, g0, h0, e1, f1, g1, h1 = (SOURCES[name][5 if place == 2 else 4]
                                      for alpha in (alpha0, alpha1) for place, name in enumerate(alpha))
    return (0xFC000000 | a0 << 20 | c0 << 15 | e0 << 12 | g0 << 9 | a1 << 5 | c1,
            b0 << 28 | b1 << 24 | e1 << 21 | g1 << 18 | d0 << 15 | f0 << 12 | h0 << 9 | d1 << 6 | f1 << 3 | h1)


def blend(numbers, cycle):
    return sum(number << 30 - 4 * place - 2 * cycle for place, number in enumerate(numbers))


def colour(dice):
    return tuple(dice.randrange(256) if dice.random() < .7 else dice.choice((0, 255)) for _ in range(4))


def tile(dice):
    """A texture and how it goes on beyond its edge."""
    kind, size = dice.choice(KINDS)
    wide, high = dice.choice((3, 4) if size == 3 else (3, 4, 5)), dice.choice((3, 4, 5))
    return dict(kind=kind, size=size, wide=wide, high=high, cms=dice.choice((0, 0, 1, 2, 3)), cmt=dice.choice((0, 0, 1, 2, 3)),
                masks=dice.choice((wide, wide, wide, 0)), maskt=dice.choice((high, high, high, 0)),
                shifts=dice.choice((0, 0, 0, 1, 15, 14)), shiftt=dice.choice((0, 0, 0, 1, 15, 14)),
                left=dice.choice((0, 0, 0, 4, 8)), top=dice.choice((0, 0, 0, 4, 6)), block=dice.random() < .5,
                palette=dice.randrange(4) if size == 0 else 0, seed=dice.randrange(8))


def tiles(dice):
    """Two of them. The palette is there for both or for none."""
    one, two = tile(dice), tile(dice)
    if one["kind"] == CI:
        two.update(kind=CI, size=two["size"] & 1)
    elif two["kind"] == CI:
        two.update(kind=IA)
    return one, two


def plain(dice):
    texture = dict(kind=RGBA, size=2, wide=4, high=4, cms=0, cmt=0, masks=4, maskt=4, shifts=0, shiftt=0, left=0, top=0,
                   block=True, palette=0, seed=1)
    return dict(shape="tri", two=False, deep=True, filter=2, table=2, mix=TEXTURED * 2, over="opaque", first="pass", cut=0,
                smooth=True, scale=(0xFFFF, 0xFFFF), zoom=.25, start=(0, 0), fog=None, depth=(0, 0, 0, 0), lod=80, colors=0,
                prim=(250, 200, 90, 160), env=(40, 90, 220, 100), haze=(200, 60, 160, 120), blend=(10, 140, 40, 90),
                shade=((255, 40, 40, 255), (40, 255, 40, 200), (40, 40, 255, 120), (250, 250, 60, 40)),
                tex0=texture, tex1=dict(texture, seed=2))


def sharp(state):
    """The chip counts how much an edge cut by alpha covers, and the screen's filter smooths it. That
    is a matter of taste: whole or no alpha there, and no filter."""
    if OVER[state["over"]][0] & CUT:
        rgb0, _, rgb1, _ = state["mix"]
        alpha = "0", "0", "0", "tex0"
        state.update(cut=0, filter=0, mix=(rgb0, alpha, rgb1, PASSED if state["two"] else alpha))
        for name in ("tex0", "tex1"):
            if state[name]["kind"] == I:
                state[name] = dict(state[name], kind=IA)


def mixing(dice, state):
    rgb, alpha = formula(dice, False), formula(dice, True)
    state.update(mix=(rgb, alpha, rgb, alpha), over="cloud")


def mixing_twice(dice, state):
    state.update(two=True, over="cloud", mix=(formula(dice, False, two=True), formula(dice, True, two=True),
                                              formula(dice, False, True, dice.random() < .5), formula(dice, True, True)))


def keys(dice, state):
    """Numbers for turning film colours into others and for cutting out by colour, which any effect can use."""
    some = "tex0", "shade", "prim", "env"
    alpha = "0", "0", "0", "1"
    a, c, d = dice.choice(some), dice.choice(("tex0", "k5", "scale", "shade")), dice.choice(some + ("0", "0"))
    state.update(mix=((a, dice.choice(("k4", "middle", "0")), c, dice.choice((a, d))), alpha) * 2, over="cloud",
                 keys=[dice.choice((dice.randrange(512), dice.randrange(256), 114, 42)) for _ in range(2)] +
                      [dice.randrange(256) for _ in range(6)])


def detail(dice, state):
    """How much of a smaller copy of the texture the chip mixes in, where there is none."""
    a, b = dice.choice(("tex0", "prim", "shade", "env")), dice.choice(("0", "env", "prim"))
    mix = (a, b, "detail", b), dice.choice(((a, b, "detail", b), ("0", "0", "0", "1")))
    state.update(two=dice.random() < .5, over="cloud", zoom=dice.choice((.25, .5, 1)))
    state.update(mix=mix + ((PASSED, PASSED) if state["two"] else mix))


def laying(dice, state):
    alpha = "tex0", "0", "shade", "0"
    state.update(over=dice.choice(list(OVER)), cut=dice.choice((0, 1)), haze=colour(dice), blend=colour(dice),
                 mix=(TEXTURED[0], alpha) * 2)
    sharp(state)


def laying_twice(dice, state):
    laying(dice, state)
    state.update(two=True, first=dice.choice(list(FIRST)), mix=state["mix"][:2] + (PASSED, PASSED))


def fog(dice, state):
    laying_twice(dice, state)
    near, far = dice.choice((300, 500, 700)), dice.choice((100, 200, 400))
    state.update(fog=(min(32767, 128000 // far), (500 - near) * 256 // far), depth=[dice.randrange(-60, 100) for _ in range(4)],
                 first=dice.choice(("fog by corner", "fog by corner", "pass")))


def formats(dice, state):
    one, _ = tiles(dice)
    state["tex0"].update({name: one[name] for name in ("kind", "size", "wide", "high", "block", "palette", "seed")},
                         masks=one["wide"], maskt=one["high"])
    shown = ("0", "0", "0", "tex0") if dice.random() < .5 else ("1", "0", "tex0.a", "0")
    state.update(mix=(shown, TEXTURED[1]) * 2, table=dice.choice((2, 3)))


def palettes(dice, state):
    """The same few pictures again and again, with other colours."""
    size = dice.randrange(2)
    state["tex0"].update(kind=CI, size=size, seed=dice.randrange(2), palette=0 if size else dice.randrange(3))
    state.update(mix=(("0", "0", "0", "tex0"), TEXTURED[1]) * 2, colors=dice.randrange(4), table=dice.choice((2, 3)))


def edges(dice, state):
    one = tile(dice)
    state["tex0"].update({name: one[name] for name in
                          ("cms", "cmt", "masks", "maskt", "shifts", "shiftt", "left", "top", "wide", "high")})
    state.update(mix=(("0", "0", "0", "tex0"), TEXTURED[1]) * 2, start=(dice.choice((0, -4, 4)), dice.choice((0, -4, 4))),
                 zoom=dice.choice((.25, .5, 1) if 14 not in (one["shifts"], one["shiftt"]) else (.25,)))


def flat(dice, state):
    state.update(shape=dice.choice(("rect", "flip")), deep=False, filter=dice.choice((0, 2)), zoom=dice.choice((.25, .5, 1)),
                 mix=(("tex0", "0", "prim", "0"), TEXTURED[1]) * 2, start=(dice.choice((0, -4, 4)), dice.choice((0, -4, 4))))


def scaled(dice, state):
    """Flat pictures at any size, mirrored ones too, with the texture's edge inside or not."""
    flat(dice, state)
    zoom = dice.choice((.125, .25, .375, .5, .75, 1, 1.5, 2))
    signs = dice.choice(((1, 1), (1, 1), (-1, -1), (1, -1), (-1, 1)))      # turned by a quarter, one way runs back
    state["tex0"].update(shifts=dice.choice((0, 0, 1, 15)), shiftt=dice.choice((0, 0, 1, 15)))
    state.update(zoom=zoom, signs=signs, start=tuple(dice.choice((0, .5, 1.25, 4)) + (16 if sign < 0 else 0) for sign in signs))


def mixed(dice, state):
    two = dice.random() < .4
    if two:
        mixing_twice(dice, state)
        state["first"] = dice.choice(list(FIRST))
    else:
        mixing(dice, state)
    shape = dice.choice(SHAPES)
    one, other = tiles(dice)
    state.update(shape=shape, deep=shape == "tri" and dice.random() < .7, filter=dice.choice((0, 2, 2)), table=dice.choice((2, 2, 3)),
                 over=dice.choice(list(OVER)), cut=dice.choice((0, 0, 0, 1)), smooth=dice.random() < .85, lod=dice.randrange(256),
                 prim=colour(dice), env=colour(dice), haze=colour(dice), blend=colour(dice), tex0=one, tex1=other,
                 shade=[colour(dice) for _ in range(4)], zoom=dice.choice((.25, .5, 1)),
                 start=(dice.choice((0, 0, 0, -4, 3.5)), dice.choice((0, 0, 0, -4, 2.25))))
    if shape == "tri":
        state["scale"] = dice.choice(((0xFFFF, 0xFFFF), (0x8000, 0x8000), (0x8000, 0xFFFF)))
    sharp(state)


def carried(dice, state, last=None):
    """The shape before with one to three things changed, out of a handful that take turns. Each is right by
    itself. A fault here is something the renderer kept from an earlier shape, or thought unchanged."""
    few = [dict(state["tex0"], kind=CI, size=size, wide=wide, high=high, cms=cms, cmt=cmt, masks=wide, maskt=high,
                block=block, seed=seed)
           for size, wide, high, cms, cmt, block, seed in ((0, 4, 3, 1, 1, True, 1), (0, 4, 4, 0, 1, True, 1),
                                                           (1, 4, 4, 1, 0, False, 2), (1, 3, 3, 0, 0, True, 2))]
    if last:
        state.update(last)
    place = lambda: dict(start=(dice.choice((0, 0, 8, 16, 40)), dice.choice((0, 0, 8, 16, 40))))
    shape = lambda: dict(zip(("shape", "deep"), dice.choice((("rect", False), ("flip", False), ("tri", False), ("tri", True)))))
    colours = ("tex0", "0", "prim", "0"), ("0", "0", "0", "tex0"), ("prim", "env", "tex0", "env"), ("0", "0", "0", "prim")
    changes = [("place", place)] * 3 + [("shape", shape)] * 3 + [
        ("zoom", lambda: dict(zoom=dice.choice((.25, .5, 1)))),
        ("texture", lambda: dict(tex0=dice.choice(few))), ("other", lambda: dict(tex1=dice.choice(few))),
        ("colors", lambda: dict(colors=dice.randrange(3))),
        ("mix", lambda: dict(two=False, mix=(dice.choice(colours), TEXTURED[1]) * 2)),
        ("mix twice", lambda: dict(two=True, mix=(("tex1", "tex0", "prim.a", "tex0"), TEXTURED[1],
                                                  ("last", "0", dice.choice(("prim", "env")), "0"), PASSED))),
        ("tint", lambda: dict(prim=colour(dice))), ("back", lambda: dict(env=colour(dice))),
        ("over", lambda: dict(over=dice.choice(("opaque", "cloud")))), ("filter", lambda: dict(filter=dice.choice((0, 2)))),
        ("before", lambda: dict(before=dice.choice(("nothing", "nothing", "fill", "copy"))))]
    for name, change in dice.sample(changes, dice.choice((1, 2, 3))) if last else changes:
        state.update(change())
    if state["shape"] == "tri":     # without a filter glN64 has them half a texel off, whatever came before
        state.update(filter=2)


# The groups, and how many of a hundred cells glN64 with our patches has wrong. What is left are edges
# cut by how much of a pixel they cover and light added until it runs over ("laying", "fog", most of
# "mixed"), both meant, and flat pictures shrunk to half and less ("scaled").
GROUPS = {"mixing": (mixing, 0), "mixing twice": (mixing_twice, 2), "keys": (keys, 0), "detail": (detail, 0),
          "laying over": (laying, 31), "laying over twice": (laying_twice, 32), "fog": (fog, 32), "formats": (formats, 0),
          "palettes": (palettes, 0), "edges": (edges, 5), "flat": (flat, 0), "scaled": (scaled, 9), "depth": (None, 9),
          "carried on": (carried, 0),
          "mixed": (mixed, 31)}


class Grid(commands.Scene):
    def __init__(self, at):
        super().__init__(at)
        self.pictures, texel = {}, commands.sprites.texel
        self.cmd(0xE7000000)
        self.cmd(0xEF000000 | 3 << 20)
        for y in range(0, 240, 10):
            back = texel(((32, 48, 64), (200, 120, 40), (90, 200, 220), (250, 250, 250))[y // 10 % 4])
            self.cmd(0xF7000000, back << 16 | back)
            self.cmd(0xF6000000 | 319 * 4 << 12 | (y + 9) * 4, y * 4)
            self.cmd(0xE7000000)
        dice = random.Random(5)
        colors = [dice.getrandbits(16) | (dice.random() < .8) for _ in range(256)]
        # The others differ from it in the later colours of each 16 only
        self.palettes = [self.keep(b"".join(struct.pack(">H", color ^ (0x5A5A * other if at % 16 > 2 else 0) & 0xFFFE)
                                            for at, color in enumerate(colors))) for other in range(4)]

    def picture(self, texture):
        """Random texels, two by two, so that a place more or less shows."""
        key = tuple(texture[name] for name in ("size", "wide", "high", "seed", "kind"))
        if key not in self.pictures:
            dice, bits = random.Random(repr(key)), 4 << texture["size"]
            wide, high = 1 << texture["wide"], 1 << texture["high"]
            texels = [[dice.getrandbits(bits) for _ in range(wide // 2)] for _ in range(high // 2)]
            self.pictures[key] = self.keep(b"".join(
                sum(texels[y // 2][x // 2] << bits * (wide - 1 - x) for x in range(wide)).to_bytes(wide * bits // 8, "big")
                for y in range(high)) + bytes(8))
        return self.pictures[key]

    def load(self, number, texture):
        cmd, kind, size, place = self.cmd, texture["kind"] << 21, texture["size"], number * 128
        wide, high = 1 << texture["wide"], 1 << texture["high"]
        bytes_wide = wide * (4 << size) // 8
        line = (wide * 2 if size == 3 else bytes_wide) + 7 >> 3
        cmd(0xE7000000)
        if texture["block"] and bytes_wide >= 8:
            loaded = max(size, 2) << 19
            words = bytes_wide // 8
            cmd(0xFD000000 | kind | loaded, self.picture(texture))
            cmd(0xF5000000 | kind | loaded | place, 7 << 24)
            cmd(0xE6000000)
            cmd(0xF3000000, 7 << 24 | (bytes_wide * high >> max(size, 2) - 1) - 1 << 12 | (2048 + words - 1) // words)
        else:
            loaded, across = max(size, 1) << 19, wide if size else wide // 2
            cmd(0xFD000000 | kind | loaded | across - 1, self.picture(texture))
            cmd(0xF5000000 | kind | loaded | line << 9 | place, 7 << 24)
            cmd(0xE6000000)
            cmd(0xF4000000, 7 << 24 | (across - 1) * 4 << 12 | (high - 1) * 4)
        cmd(0xE7000000)
        cmd(0xF5000000 | kind | size << 19 | line << 9 | place,
            number << 24 | texture["palette"] << 20 | texture["cmt"] << 18 | texture["maskt"] << 14 | texture["shiftt"] << 10 |
            texture["cms"] << 8 | texture["masks"] << 4 | texture["shifts"])
        cmd(0xF2000000 | texture["left"] << 12 | texture["top"],
            number << 24 | texture["left"] + (wide - 1) * 4 << 12 | texture["top"] + (high - 1) * 4)

    def draw(self, number, state, last=None):
        """With @last only what changed since."""
        cmd = self.cmd
        x, y, size = number % ACROSS * CELL + 4, number // ACROSS * CELL + 4, CELL - 8
        new = lambda *names: last is None or any(last[name] != state[name] for name in names)
        if new("tex0", "tex1", "colors"):
            cmd(0xE7000000)
            cmd(0xFD000000 | 2 << 19, self.palettes[state["colors"]])
            cmd(0xE8000000)
            cmd(0xF5000000 | 256, 7 << 24)
            cmd(0xE6000000)
            cmd(0xF0000000, 7 << 24 | 255 << 14)
            self.load(0, state["tex0"])
            self.load(1, state["tex1"])
        before = state.get("before", "nothing")
        if before != "nothing":     # what the shape then covers
            cmd(0xE7000000)
            cmd(0xEF000000 | (3 if before == "fill" else 2) << 20 | (state["table"] << 14 if state["tex0"]["kind"] == CI else 0))
            if before == "fill":
                cmd(0xF7000000, 0x07C107C1)
                cmd(0xF6000000 | (x + size - 1) * 4 << 12 | (y + size - 1) * 4, x * 4 << 12 | y * 4)
            else:
                cmd(0xE4000000 | (x + size - 1) * 4 << 12 | (y + size - 1) * 4, x * 4 << 12 | y * 4)
                cmd(0xE1000000, 0)
                cmd(0xF1000000, 4 << 26 | 1 << 10)
        flags, way = OVER[state["over"]]
        first = FIRST[state["first"]] if state["two"] else way
        cmd(0xE7000000)
        if before != "nothing" or new("two", "deep", "filter", "table", "tex0", "over", "first", "cut"):
            cmd(0xEF000000 | state["two"] << 20 | state["deep"] << 19 |
                (state["table"] << 14 if state["tex0"]["kind"] == CI else 0) | state["filter"] << 12 | 0xCF0,
                flags | blend(first, 0) | blend(way, 1) | state["cut"])
        if new("mix"):
            cmd(*combine(*state["mix"]))
        if state.get("keys") and new("keys"):
            k4, k5, *red, green, green_scale, blue, blue_scale = state["keys"]
            cmd(0xEC000000, k4 << 9 | k5)
            cmd(0xEB000000, red[0] << 8 | red[1])
            cmd(0xEA000000, green << 24 | green_scale << 16 | blue << 8 | blue_scale)
        for command, name in ((0xFA000000 | state["lod"], "prim"), (0xFB000000, "env"), (0xF8000000, "haze"), (0xF9000000, "blend")):
            if new(name, "lod"):
                cmd(command, int.from_bytes(bytes(state[name]), "big"))
        (s, t), step = state["start"], state["zoom"]
        if state["shape"] != "tri":
            cmd((0xE4 if state["shape"] == "rect" else 0xE5) << 24 | (x + size) * 4 << 12 | (y + size) * 4, x * 4 << 12 | y * 4)
            cmd(0xE1000000, (int(s * 32) & 0xFFFF) << 16 | int(t * 32) & 0xFFFF)
            steps = [int(step * sign * 1024) & 0xFFFF for sign in state.get("signs", (1, 1))]
            cmd(0xF1000000, steps[0] << 16 | steps[1])
            return
        self.mode((commands.SMOOTH if state["smooth"] else 4) | (0x10000 if state["fog"] else 0))
        if state["fog"]:
            cmd(0xDB080000, (state["fog"][0] & 0xFFFF) << 16 | state["fog"][1] & 0xFFFF)
        cmd(0xD7000002, state["scale"][0] << 16 | state["scale"][1])
        # A place in the texture, before the scale halves it and the chip without "deep"
        place = [int(32 * (1 if state["deep"] else 2) * (2 if scale == 0x8000 else 1)) for scale in state["scale"]]
        corners = (0, 0), (size, 0), (size, size), (0, size)
        cmd(0x01000000 | 4 << 12 | 8, self.keep(b"".join(
            struct.pack(">hhhHhh4B", x + right - 160, 120 - y - down, state["depth"][n], 0,
                        int((right * step + s) * place[0]), int((down * step + t) * place[1]), *state["shade"][n])
            for n, (right, down) in enumerate(corners))))
        self.fill()

    def start_depth(self):
        cmd = self.cmd
        cmd(0xE7000000)
        cmd(0xFE000000, DEPTHS)
        cmd(0xFF000000 | 2 << 19 | 319, DEPTHS)
        cmd(0xEF000000 | 3 << 20)
        cmd(0xF7000000, 0xFFFCFFFC)
        cmd(0xF6000000 | 319 * 4 << 12 | 239 * 4)
        cmd(0xE7000000)
        cmd(0xFF000000 | 2 << 19 | 319, self.at.FB)
        cmd(0xE7000000)

    def draw_deep(self, number, shapes):
        cmd = self.cmd
        for (right, down, size), shape in zip(((2, 2, 30), (8, 8, 28), (5, 14, 24)), shapes):
            x, y = number % ACROSS * CELL + right, number // ACROSS * CELL + down
            how = READ | FULL | FORCE | blend((0, 0, 1, 0), 0) if shape["through"] else FORCE | blend((0, 3, 0, 2), 0)
            cmd(0xE7000000)
            cmd(0xEF000CF0, how | shape["asks"] << 4 | shape["keeps"] << 5 | shape["way"] << 10 | (shape["one"] is not None) << 2)
            cmd(0xFCFFFFFF, 0xFFFDF6FB)
            cmd(0xFA000000, int.from_bytes(bytes(shape["colour"]), "big") << 8 | (110 if shape["through"] else 255))
            if shape["one"] is not None:
                cmd(0xEE000000, shape["one"] << 16)
            if shape["shape"] == "rect":
                cmd(0xF6000000 | (x + size) * 4 << 12 | (y + size) * 4, x * 4 << 12 | y * 4)
                continue
            self.mode(commands.SMOOTH | (1 if shape["asks"] or shape["keeps"] else 0))
            cmd(0x01000000 | 4 << 12 | 8, self.keep(b"".join(
                struct.pack(">hhhHhh4B", x + r - 160, 120 - y - d, depth, 0, 0, 0, 0, 0, 0, 0)
                for (r, d), depth in zip(((0, 0), (size, 0), (size, size), (0, size)), shape["depth"]))))
            self.fill()


def deep(dice):
    """Two or three shapes across each other, or one laid onto another. The depth comes from the
    corners, or one for the whole shape from the game: one kind in a cell, since where the
    two meet depends on the program that places the corners, not on the chip."""
    one, shapes = dice.random() < .4, []
    for number in range(dice.choice((2, 3))):
        a, b, c = (dice.randrange(-70, 71) for _ in range(3))
        asks, keeps = dice.choice(((1, 1), (1, 1), (1, 0), (0, 1))) if number else (1, 1)
        shapes.append(dict(shape="rect" if one and number else "tri", asks=asks, keeps=keeps, way=dice.choice((0, 0, 1, 2)) if number else 0,
                           through=number > 0 and dice.random() < .3, colour=colour(dice)[:3],
                           depth=(a,) * 4 if dice.random() < .3 else (a, b, c, a + c - b),
                           one=dice.randrange(0x200, 0x7E00) if one else None))
    if one:  # the exact renderer's front end gives a triangle no single depth
        shapes[0].update(shape="rect")
    elif dice.random() < .4:
        shapes[1].update(depth=shapes[0]["depth"], way=3, asks=1)
    return shapes


def doubled(frame):
    """Angrylion's picture has the console's own size, and five bits a colour. The others' is twice that."""
    if len(frame) % 1280 or not 200 <= len(frame) // 1280 <= 240:
        sys.exit("The exact core has no Angrylion in it, so another renderer answered. Build all of it with HAVE_THR_AL=1.")
    whole, out = bytes(value * 255 // 248 if value < 248 else 255 for value in range(256)), []
    frame = frame.translate(whole) + bytes(1280 * 240 - len(frame))
    for at in range(0, len(frame), 1280):
        out += [b"".join(frame[x:x + 4] * 2 for x in range(at, at + 1280, 4))] * 2
    return b"".join(out)


def cells(frame, exact):
    """How much of each cell is far from what the exact picture has around there."""
    row, wrong = 640 * 4, []
    around = [dy * row + dx * 4 for dy in (-2, 0, 2) for dx in (-2, 0, 2)]
    for number in range(ACROSS * DOWN):
        left, top, far, all_of = number % ACROSS * CELL * 2, number // ACROSS * CELL * 2, 0, 0
        for y in range(top + 14, top + 66, 2):
            for at in range(y * row + (left + 14) * 4, y * row + (left + 66) * 4, 8):
                all_of += 1
                for part in range(at, at + 3):
                    near = [exact[part + step] for step in around]
                    if not min(near) - 20 <= frame[part] <= max(near) + 20:
                        far += 1
                        break
        wrong.append(far / all_of)
    return wrong


def build(at, group, seed):
    """The cartridge, and what each cell is."""
    dice, grid, states = random.Random(f"{group} {seed}"), Grid(at), []
    if group == "depth":
        grid.start_depth()
        for number in range(ACROSS * DOWN):
            states.append(deep(dice))
            grid.draw_deep(number, states[-1])
        return grid.finish(), states
    for number in range(ACROSS * DOWN):
        state = plain(dice)
        last = states[-1] if states else None
        if group == "carried on":
            carried(dice, state, last)
        else:
            GROUPS[group][0](dice, state)
        if group == "mixed" and last:
            for names in ("two", "mix", "first"), ("tex0", "tex1"), *((name,) for name in state if name not in
                                                                    ("two", "mix", "first", "tex0", "tex1", "shape", "deep", "scale")):
                if dice.random() < .5:
                    state.update({name: last[name] for name in names})
            sharp(state)
        states.append(state)
        grid.draw(number, state, last if group in ("mixed", "carried on") else None)
    return grid.finish(), states


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--exact", type=Path, help="the core with Angrylion; TREE's own if left out")
    options.add_argument("--renderers", default="gln64")
    options.add_argument("--only", help="groups, with commas between")
    options.add_argument("--grids", type=int, default=2, help="pictures of 48 cells for each group")
    options.add_argument("--pictures", type=Path)
    options = options.parse_args()

    sys.path.insert(0, str(options.tree.resolve() / "tools/ci"))
    import gliden64_hle_dl as at
    # Out of the way of the long lists drawn here
    at.UCODE, at.UDATA = 0x3C0000, 0x3C1000
    at.VTX, at.MTX, at.VP, at.TEX, at.PAL = 0x3B0000, 0x3B1000, 0x3B2000, 0x3B3000, 0x3B3C00
    exact = options.exact or options.tree / "parallel_n64_libretro.so"
    failed = False
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(min(4, os.cpu_count())) as pool:
        (Path(folder) / "sys").mkdir()

        def play(areas, core, renderer, *chosen):
            handle, name = tempfile.mkstemp(".z64", dir=folder)
            os.close(handle)
            at.cartridge(name, False, "BIRD DRAWING", areas=areas)
            # A renderer notes a game's shaders under these eight bytes and builds them all at the next
            # start. Under one name for every picture that grew to 15 GB of memory.
            with open(name, "r+b") as cartridge:
                known = hashlib.sha1(cartridge.read()).digest()[:8]
                cartridge.seek(0x10)
                cartridge.write(known)
            return at.run(str(options.tree.resolve() / "lrhost_gl"), str(core.resolve()), name, folder, "opengl", renderer,
                          options=chosen)

        for group in options.only.split(",") if options.only else GROUPS:
            # What is kept from an earlier shape shows in few of the later ones, 14 of 1000 at the last fault
            number_of = options.grids * (10 if group == "carried on" else 1)
            grids = [build(at, group, seed) for seed in range(number_of)]
            right = list(pool.map(lambda grid: doubled(play(grid[0], exact, "angrylion", "parallel-n64-angrylion-vioverlay=Unfiltered")),
                                  grids))
            for renderer in options.renderers.split(","):
                frames = list(pool.map(lambda grid: play(grid[0], options.core, renderer), grids))
                wrong = [(share, seed, number) for seed, (frame, exactly) in enumerate(zip(frames, right))
                         for number, share in enumerate(cells(frame, exactly)) if share > .05]
                count = number_of * ACROSS * DOWN
                bad = len(wrong) * 100 > GROUPS[group][1] * count
                failed |= bad
                print(f"{'WRONG' if bad else 'ok   '} {renderer}, {group}: {len(wrong)} of {count} cells wrong")
                for share, seed, number in sorted(wrong, reverse=True)[:4 if bad else 0]:
                    print(f"      {share:.0%} of cell {number}, picture {seed}: {grids[seed][1][number]}")
                if options.pictures:
                    options.pictures.mkdir(parents=True, exist_ok=True)
                    for seed, frame in enumerate(frames):
                        for name, data in ((renderer, frame), ("exact", right[seed])):
                            commands.microcodes.save(data, options.pictures / f"{group.replace(' ', '-')}-{seed}-{name}.png")
    return failed


if __name__ == "__main__":
    sys.exit(main())
