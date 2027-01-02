#!/usr/bin/env python3
"""A bounded, original ES2 3D rendering program, observed only through stdout and pixels."""
import argparse
from array import array
import ctypes as C
import json
import os
from pathlib import Path
import sys
import zlib

from font import FONT

W, H = 256, 192
I, U, F, P, B = C.c_int, C.c_uint, C.c_float, C.c_void_p, C.c_ubyte
GL_DEPTH_TEST = 0x0B71
GL_SCISSOR_TEST = 0x0C11
GL_COLOR_BUFFER_BIT = 0x4000
GL_DEPTH_BUFFER_BIT = 0x0100


def bind(lib, name, result, *args):
    func = getattr(lib, name)
    func.restype = result
    func.argtypes = args
    return func


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class NoBackend(Exception):
    """No usable software EGL implementation on this machine."""


def geometry(layer, mirrored):
    # Four differently distant planes per cell, with two triangles per plane.
    # Eye-space z is negative; multiply the desired projected x/y by distance.
    # The vertex shader performs the perspective division.
    x0, y0, x1, y1, distance = (
        (0, 0, 8, 8, 4), (1, 1, 7, 6, 2),
        (3, 2, 8, 8, 1), (2, 3, 6, 7, 3),
    )[layer]
    vertices = array("f")
    for ty in range(23):
        for tx in range(32):
            left, right = x0, x1
            if (tx + ty + mirrored) & 1:
                left, right = 8 - right, 8 - left
            color = (tx * 3 + ty * 5 + 2 * layer) & 7
            rgb = tuple(float((color >> k) & 1) for k in range(3))
            for x, y in ((left, y0), (right, y0), (left, y1),
                         (left, y1), (right, y0), (right, y1)):
                vertices.extend(((2 * (tx * 8 + x) / W - 1) * distance,
                                 (2 * (ty * 8 + y) / H - 1) * distance,
                                 -distance, *rgb))
    return vertices


class Renderer:
    def __init__(self):
        # This workstream is explicitly a software-host diagnostic.
        os.environ["LIBGL_ALWAYS_SOFTWARE"] = "1"
        os.environ["EGL_PLATFORM"] = "surfaceless"
        os.environ["MESA_SHADER_CACHE_DISABLE"] = "true"
        try:
            e = C.CDLL("libEGL.so.1")
            g = C.CDLL("libGLESv2.so.2")
        except OSError as exc:
            raise NoBackend(str(exc)) from exc
        self.e = e
        self.g = g
        self.display = bind(e, "eglGetDisplay", P, P)(None)
        self.context = self.surface = None
        major, minor = I(), I()
        if not self.display or not bind(e, "eglInitialize", U, P, P, P)(
                self.display, C.byref(major), C.byref(minor)):
            raise NoBackend("no surfaceless EGL display")
        try:
            cfg, count = P(), I()
            attrs = (I * 19)(0x3033, 1, 0x3040, 4, 0x3024, 8, 0x3023, 8,
                             0x3022, 8, 0x3021, 8, 0x3025, 16,
                             0x3032, 0, 0x3031, 0, 0x3038)
            choose = bind(e, "eglChooseConfig", U, P, P, P, I, P)
            require(choose(self.display, attrs, C.byref(cfg), 1, C.byref(count))
                    and count.value, "no matching RGBA8/depth EGL config")
            require(bind(e, "eglBindAPI", U, U)(0x30A0), "bind GLES")
            self.context = bind(e, "eglCreateContext", P, P, P, P, P)(
                self.display, cfg, None, (I * 3)(0x3098, 2, 0x3038))
            self.surface = bind(e, "eglCreatePbufferSurface", P, P, P, P)(
                self.display, cfg, (I * 5)(0x3057, W, 0x3056, H, 0x3038))
            require(self.context and self.surface, "create GLES context/pbuffer")
            require(bind(e, "eglMakeCurrent", U, P, P, P, P)(
                self.display, self.surface, self.surface, self.context),
                "make current")
            self.setup()
        except BaseException:
            self.close()
            raise

    def f(self, name, result, *args):
        return bind(self.g, "gl" + name, result, *args)

    def setup(self):
        f = self.f
        renderer = f("GetString", C.c_char_p, U)(0x1F01)
        if not renderer or not any(s in renderer.lower()
                                   for s in (b"llvmpipe", b"softpipe", b"swrast")):
            raise NoBackend("software Mesa renderer not confirmed: " + str(renderer))
        print(f"GLES software renderer: {renderer.decode()}", file=sys.stderr)
        for enum, expected in ((0x0D52, 8), (0x0D53, 8), (0x0D54, 8), (0x0D55, 8),
                               (0x80A9, 0)):
            v = I()
            f("GetIntegerv", None, U, P)(enum, C.byref(v))
            require(v.value == expected, f"framebuffer parameter {enum:#x}: {v.value}")
        v = I()
        f("GetIntegerv", None, U, P)(0x0D56, C.byref(v))
        require(v.value >= 16, "expected at least 16 depth bits")
        vert = self.shader(0x8B31, """
            attribute vec3 eye;
            attribute vec3 color;
            varying lowp vec3 ink;
            uniform vec3 flip;
            void main() {
                gl_Position = vec4(eye.xy, -1.25 * eye.z - 1.125, -eye.z);
                ink = mix(color, vec3(1.0) - color, flip);
            }
        """)
        frag = self.shader(0x8B30, """
            precision lowp float;
            varying lowp vec3 ink;
            void main() { gl_FragColor = vec4(ink, 1.0); }
        """)
        self.program = f("CreateProgram", U)()
        for sh in (vert, frag):
            f("AttachShader", None, U, U)(self.program, sh)
        f("BindAttribLocation", None, U, U, C.c_char_p)(self.program, 0, b"eye")
        f("BindAttribLocation", None, U, U, C.c_char_p)(self.program, 1, b"color")
        f("LinkProgram", None, U)(self.program)
        status = I()
        f("GetProgramiv", None, U, U, P)(self.program, 0x8B82, C.byref(status))
        require(status.value, "link 3D program")
        f("UseProgram", None, U)(self.program)
        self.flip = f("GetUniformLocation", I, U, C.c_char_p)(self.program, b"flip")
        require(self.flip >= 0, "flip uniform")
        self.vbos = (U * 8)()
        f("GenBuffers", None, I, P)(8, self.vbos)
        self.counts = []
        for phase in range(2):
            for layer in range(4):
                vertices = geometry(layer, phase)
                raw = (F * len(vertices)).from_buffer(vertices)
                f("BindBuffer", None, U, U)(0x8892, self.vbos[phase * 4 + layer])
                f("BufferData", None, U, C.c_ssize_t, P, U)(
                    0x8892, len(vertices) * C.sizeof(F), raw, 0x88E4)
                self.counts.append(len(vertices) // 6)
        f("Viewport", None, I, I, I, I)(0, 0, W, H)
        f("Disable", None, U)(0x0BD0)  # dithering
        f("Disable", None, U)(0x0BE2)  # blending
        f("DepthFunc", None, U)(0x0201)
        f("ClearDepthf", None, F)(1)
        for attrib in (0, 1):
            f("EnableVertexAttribArray", None, U)(attrib)
        require(f("GetError", U)() == 0, "GLES setup error")

    def shader(self, stage, source):
        f = self.f
        obj = f("CreateShader", U, U)(stage)
        strings = (C.c_char_p * 1)(source.encode())
        f("ShaderSource", None, U, I, P, P)(obj, 1, strings, None)
        f("CompileShader", None, U)(obj)
        status = I()
        f("GetShaderiv", None, U, U, P)(obj, 0x8B81, C.byref(status))
        if not status.value:
            log = C.create_string_buffer(4096)
            f("GetShaderInfoLog", None, U, I, P, P)(obj, len(log), None, log)
            raise RuntimeError(log.value.decode())
        return obj

    def read(self):
        data = (B * (W * H * 4))()
        self.f("ReadPixels", None, I, I, I, I, U, U, P)(
            0, 0, W, H, 0x1908, 0x1401, data)
        require(self.f("GetError", U)() == 0, "GLES readback error")
        return bytes(data)

    def frame(self, position):
        f = self.f
        phase = position & 1
        f("ClearColor", None, F, F, F, F)(0, 0, 0, 1)
        f("Clear", None, U)(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        f("Enable", None, U)(GL_DEPTH_TEST)
        f("Uniform3f", None, I, F, F, F)(
            self.flip, *(float((position >> k) & 1) for k in range(3)))
        # Draw all tiles of each plane batch, with differing order every frame.
        for layer in ((2, 0, 3, 1) if phase else (1, 3, 0, 2)):
            index = phase * 4 + layer
            f("BindBuffer", None, U, U)(0x8892, self.vbos[index])
            for attrib, offset in ((0, 0), (1, 3 * C.sizeof(F))):
                f("VertexAttribPointer", None, U, I, U, B, I, P)(
                    attrib, 3, 0x1406, 0, 6 * C.sizeof(F), P(offset))
            f("DrawArrays", None, U, I, I)(4, 0, self.counts[index])
        scene = self.read()
        checksum = zlib.crc32(scene)
        f("Disable", None, U)(GL_DEPTH_TEST)
        f("Enable", None, U)(GL_SCISSOR_TEST)
        f("ClearColor", None, F, F, F, F)(1, 1, 1, 1)
        scissor = f("Scissor", None, I, I, I, I)
        clear = f("Clear", None, U)
        marker = f"{position:08X} {checksum:08X}"
        for i, char in enumerate(marker):
            for r, line in enumerate(FONT[char].split("/")):
                for c, bit in enumerate(line):
                    if bit == "1":
                        scissor(2 + i * 8 + c * 2, 190 - r, 2, 1)
                        clear(GL_COLOR_BUFFER_BIT)
        f("Disable", None, U)(GL_SCISSOR_TEST)
        return checksum, self.read()

    def close(self):
        e = self.e
        if self.display:
            bind(e, "eglMakeCurrent", U, P, P, P, P)(self.display, None, None, None)
            if self.context:
                bind(e, "eglDestroyContext", U, P, P)(self.display, self.context)
            if self.surface:
                bind(e, "eglDestroySurface", U, P, P)(self.display, self.surface)
            bind(e, "eglTerminate", U, P)(self.display)


def ppm(rgba):
    """Actual readback in top-down RGB format for convenient visual inspection."""
    rows = reversed([rgba[y * W * 4:(y + 1) * W * 4] for y in range(H)])
    return f"P6\n{W} {H}\n255\n".encode() + b"".join(
        bytes(component for i, component in enumerate(row) if i % 4 != 3)
        for row in rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frames", type=int, default=120)
    p.add_argument("--checkpoint", type=int, default=17)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if not 1 <= args.frames <= 4096 or not 1 <= args.checkpoint <= args.frames:
        p.error("bounded frame/checkpoint counts required")
    if (args.frames + args.checkpoint - 1) // args.checkpoint > 64:
        p.error("at most 64 checkpoint images")
    if not args.output.is_dir():
        p.error("provide an existing new output directory")
    try:
        renderer = Renderer()
    except NoBackend as exc:
        print(f"SKIP: {exc}", file=sys.stderr)
        return 77
    try:
        for position in range(1, args.frames + 1):
            checksum, image = renderer.frame(position)
            if position % args.checkpoint == 0 or position == args.frames:
                with (args.output / f"frame-{position:08X}.rgba").open("xb") as file:
                    file.write(image)
                with (args.output / f"frame-{position:08X}.ppm").open("xb") as file:
                    file.write(ppm(image))
            print(json.dumps(dict(position=position, scene_crc32=f"{checksum:08X}",
                                  image_crc32=f"{zlib.crc32(image):08X}")), flush=True)
    finally:
        renderer.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
