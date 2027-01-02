#!/usr/bin/env python3
"""Render original 8x8 test scene through public EGL and OpenGL ES 2 APIs.

Backend-only adapter; output is exactly 256 RGBA bytes, logical row 0 first.
"""
import ctypes as C
import os
import sys

U = C.c_uint
I = C.c_int
F = C.c_float
P = C.c_void_p
B = C.c_ubyte


def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype = result
    f.argtypes = args
    return f


def main():
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--second-pass"):
        raise SystemExit("usage: gles.py OUT.rgba [--second-pass]")
    second_pass = len(sys.argv) == 3
    # Default to the ordinary Mesa headless EGL route, but allow a caller to
    # provide another EGL platform/renderer (for example, a matched guest).
    os.environ.setdefault("EGL_PLATFORM", "surfaceless")
    try:
        e = C.CDLL("libEGL.so.1")
        g = C.CDLL("libGLESv2.so.2")
    except OSError as exc:
        print(f"SKIP: EGL/GLES libraries unavailable: {exc}", file=sys.stderr)
        return 77
    display = bind(e, "eglGetDisplay", P, P)(None)
    a, b = I(), I()
    if not display or not bind(e, "eglInitialize", U, P, P, P)(display, C.byref(a), C.byref(b)):
        print("SKIP: no EGL display backend", file=sys.stderr)
        return 77
    choose = bind(e, "eglChooseConfig", U, P, P, P, I, P)
    cfg, n = P(), I()
    # Pbuffer, ES2, RGB8/A8. Depth lives in the separate FBO.
    attrs = (I * 13)(0x3033, 1, 0x3040, 4, 0x3024, 8, 0x3023, 8,
                     0x3022, 8, 0x3021, 8, 0x3038)
    assert choose(display, attrs, C.byref(cfg), 1, C.byref(n)) and n.value
    assert bind(e, "eglBindAPI", U, U)(0x30A0)
    context = bind(e, "eglCreateContext", P, P, P, P, P)(
        display, cfg, None, (I * 3)(0x3098, 2, 0x3038))
    surface = bind(e, "eglCreatePbufferSurface", P, P, P, P)(
        display, cfg, (I * 5)(0x3057, 8, 0x3056, 8, 0x3038))
    assert context and surface
    current = bind(e, "eglMakeCurrent", U, P, P, P, P)
    assert current(display, surface, surface, context)

    # Public GLES2 API signatures and enum values.
    def f(name, result, *args):
        return bind(g, "gl" + name, result, *args)

    get_string = f("GetString", C.c_char_p, U)
    print("GLES renderer:", get_string(0x1F01), get_string(0x1F02))
    gen_tex = f("GenTextures", None, I, P)
    bind_tex = f("BindTexture", None, U, U)
    teximage = f("TexImage2D", None, U, I, I, I, I, I, U, U, P)
    param = f("TexParameteri", None, U, U, I)
    color, sample = U(), U()
    gen_tex(1, C.byref(color))
    bind_tex(0x0DE1, color)
    teximage(0x0DE1, 0, 0x1908, 8, 8, 0, 0x1908, 0x1401, None)
    param(0x0DE1, 0x2801, 0x2600)
    param(0x0DE1, 0x2800, 0x2600)

    fb, depth = U(), U()
    f("GenFramebuffers", None, I, P)(1, C.byref(fb))
    f("BindFramebuffer", None, U, U)(0x8D40, fb)
    f("FramebufferTexture2D", None, U, U, U, U, I)(0x8D40, 0x8CE0, 0x0DE1, color, 0)
    f("GenRenderbuffers", None, I, P)(1, C.byref(depth))
    f("BindRenderbuffer", None, U, U)(0x8D41, depth)
    f("RenderbufferStorage", None, U, U, I, I)(0x8D41, 0x81A5, 8, 8)
    f("FramebufferRenderbuffer", None, U, U, U, U)(0x8D40, 0x8D00, 0x8D41, depth)
    assert f("CheckFramebufferStatus", U, U)(0x8D40) == 0x8CD5
    bits = I()
    for channel in (0x0D52, 0x0D53, 0x0D54, 0x0D55):
        f("GetIntegerv", None, U, P)(channel, C.byref(bits))
        assert bits.value == 8, "scene contract requires RGBA8"

    gen_tex(1, C.byref(sample))
    bind_tex(0x0DE1, sample)
    colors = (B * 16)(255, 0, 0, 255, 0, 255, 0, 255,
                      0, 0, 255, 255, 255, 255, 255, 255)
    teximage(0x0DE1, 0, 0x1908, 2, 2, 0, 0x1908, 0x1401, colors)
    for name in (0x2802, 0x2803):
        param(0x0DE1, name, 0x812F)
    param(0x0DE1, 0x2801, 0x2600)
    param(0x0DE1, 0x2800, 0x2600)

    create_shader = f("CreateShader", U, U)
    shader_source = f("ShaderSource", None, U, I, P, P)
    compile_shader = f("CompileShader", None, U)
    get_shader = f("GetShaderiv", None, U, U, P)
    def shader(stage, source):
        obj = create_shader(stage)
        strings = (C.c_char_p * 1)(source.encode())
        shader_source(obj, 1, strings, None)
        compile_shader(obj)
        ok = I()
        get_shader(obj, 0x8B81, C.byref(ok))
        if not ok.value:
            log = C.create_string_buffer(4096)
            f("GetShaderInfoLog", None, U, I, P, P)(obj, len(log), None, log)
            raise RuntimeError(log.value)
        return obj

    vert = shader(0x8B31, """
        attribute vec2 pos;
        uniform float z;
        void main() { gl_Position = vec4(pos, z, 1.0); }
    """)
    frag = shader(0x8B30, """
        precision mediump float;
        uniform vec4 ink;
        uniform vec2 uv;
        uniform int sample_mode;
        uniform sampler2D tile;
        void main() {
            if (sample_mode == 1) gl_FragColor = texture2D(tile, uv);
            else if (sample_mode == 2)
                gl_FragColor = texture2D(tile, vec2(1.0) - gl_FragCoord.xy / 8.0);
            else gl_FragColor = ink;
        }
    """)
    program = f("CreateProgram", U)()
    attach = f("AttachShader", None, U, U)
    attach(program, vert)
    attach(program, frag)
    f("BindAttribLocation", None, U, U, C.c_char_p)(program, 0, b"pos")
    f("LinkProgram", None, U)(program)
    ok = I()
    f("GetProgramiv", None, U, U, P)(program, 0x8B82, C.byref(ok))
    assert ok.value, "link failed"
    f("UseProgram", None, U)(program)
    location = f("GetUniformLocation", I, U, C.c_char_p)
    loc = {n: location(program, n.encode()) for n in ("z", "ink", "uv", "sample_mode", "tile")}
    assert min(loc.values()) >= 0
    u1i = f("Uniform1i", None, I, I)
    u1f = f("Uniform1f", None, I, F)
    u2f = f("Uniform2f", None, I, F, F)
    u4f = f("Uniform4f", None, I, F, F, F, F)
    u1i(loc["tile"], 0)
    enable = f("Enable", None, U)
    disable = f("Disable", None, U)
    disable(0x0BD0)  # DITHER
    disable(0x0B71)  # DEPTH_TEST
    disable(0x0BE2)  # BLEND
    f("Viewport", None, I, I, I, I)(0, 0, 8, 8)
    f("ClearColor", None, F, F, F, F)(0, 0, 0, 1)
    f("ClearDepthf", None, F)(1)
    f("Clear", None, U)(0x4000 | 0x0100)
    enable(0x0C11)  # SCISSOR_TEST
    scissor = f("Scissor", None, I, I, I, I)
    verts = (F * 6)(-1, -1, 3, -1, -1, 3)
    f("EnableVertexAttribArray", None, U)(0)
    f("VertexAttribPointer", None, U, I, U, B, I, P)(0, 2, 0x1406, 0, 0, verts)
    draw = f("DrawArrays", None, U, I, I)

    def paint(box, rgba, z=0, uv=None):
        scissor(*box)
        u1f(loc["z"], z)
        u4f(loc["ink"], *rgba)
        u1i(loc["sample_mode"], int(uv is not None))
        if uv is not None:
            u2f(loc["uv"], *uv)
        draw(4, 0, 3)

    paint((1, 1, 2, 2), (1, 0, 0, 1))
    paint((4, 0, 4, 4), (0, 0, 1, 1))
    enable(0x0BE2)
    f("BlendFuncSeparate", None, U, U, U, U)(0x0302, 0x0303, 1, 0x0303)
    paint((4, 0, 4, 4), (1, 0, 0, 0.5))
    disable(0x0BE2)
    enable(0x0B71)
    f("DepthFunc", None, U)(0x0201)  # LESS
    paint((0, 4, 4, 4), (0, 0, 1, 1), 0.5)
    paint((0, 4, 4, 4), (0, 1, 0, 1), -0.5)
    paint((0, 4, 4, 4), (1, 0, 0, 1), 0)
    disable(0x0B71)
    for x, y, uv in ((4, 4, (.25, .25)), (5, 4, (.75, .25)),
                     (4, 6, (.25, .75)), (5, 6, (.75, .75))):
        paint((x, y, 1, 2), (0, 0, 0, 0), uv=uv)
    param(0x0DE1, 0x2801, 0x2601)
    param(0x0DE1, 0x2800, 0x2601)
    paint((6, 4, 2, 4), (0, 0, 0, 0), uv=(.5, .5))

    if second_pass:
        # A distinct RGBA8 offscreen destination. Do not read back the first
        # target, transform it on the CPU, or attach the sampled texture to
        # the active framebuffer. The draws themselves order the two passes.
        target, final_fb = U(), U()
        gen_tex(1, C.byref(target))
        bind_tex(0x0DE1, target)
        teximage(0x0DE1, 0, 0x1908, 8, 8, 0, 0x1908, 0x1401, None)
        param(0x0DE1, 0x2801, 0x2600)
        param(0x0DE1, 0x2800, 0x2600)
        f("GenFramebuffers", None, I, P)(1, C.byref(final_fb))
        f("BindFramebuffer", None, U, U)(0x8D40, final_fb)
        f("FramebufferTexture2D", None, U, U, U, U, I)(0x8D40, 0x8CE0, 0x0DE1, target, 0)
        assert f("CheckFramebufferStatus", U, U)(0x8D40) == 0x8CD5
        for channel in (0x0D52, 0x0D53, 0x0D54, 0x0D55):
            f("GetIntegerv", None, U, P)(channel, C.byref(bits))
            assert bits.value == 8, "second pass requires RGBA8"

        bind_tex(0x0DE1, color)
        param(0x0DE1, 0x2801, 0x2600)
        param(0x0DE1, 0x2800, 0x2600)
        disable(0x0C11)
        u1f(loc["z"], 0)
        u1i(loc["sample_mode"], 2)
        draw(4, 0, 3)

        # On the first render target, column 0 is black and column 1 is
        # red in rows 1 and 2. Their shared edge gives a half-red sample.
        param(0x0DE1, 0x2801, 0x2601)
        param(0x0DE1, 0x2800, 0x2601)
        enable(0x0C11)
        paint((0, 0, 1, 1), (0, 0, 0, 0), uv=(1/8, 2/8))

    out = (B * 256)()
    f("ReadPixels", None, I, I, I, I, U, U, P)(0, 0, 8, 8, 0x1908, 0x1401, out)
    assert f("GetError", U)() == 0, "GLES error"
    with open(sys.argv[1], "wb") as fp:
        fp.write(bytes(out))
    current(display, None, None, None)
    bind(e, "eglDestroyContext", U, P, P)(display, context)
    bind(e, "eglDestroySurface", U, P, P)(display, surface)
    bind(e, "eglTerminate", U, P)(display)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
