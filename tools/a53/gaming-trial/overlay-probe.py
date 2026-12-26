#!/usr/bin/env python3
# Lab only, on a unit at the menu: draws into memory, never on the screen. A second, no files.
#   python3 -B overlay-probe.py [cull]
# The Dreamcast gives each corner 1/w instead of a depth. Menus and scores laid over a picture use huge ones, so
# that nothing covers them. Flycast makes w = 1/z of it. Which z does the graphics chip still draw? Its own
# vertex and depth lines (gles.cpp), a rectangle for every power of two, and how many of its pixels came.
import ctypes as C, os, sys
os.environ.setdefault('EGL_PLATFORM', 'surfaceless')
E, G = C.CDLL('libEGL.so.1'), C.CDLL('libGLESv2.so.2')
E.eglGetDisplay.restype = E.eglCreateContext.restype = C.c_void_p; G.glGetString.restype = C.c_char_p
E.eglGetDisplay.argtypes = [C.c_void_p]; E.eglInitialize.argtypes = [C.c_void_p]*3; E.eglChooseConfig.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.c_int, C.c_void_p]
E.eglCreateContext.argtypes = [C.c_void_p]*4; E.eglMakeCurrent.argtypes = [C.c_void_p]*4
G.glUniform1f.argtypes = [C.c_int, C.c_float]; G.glClearColor.argtypes = [C.c_float]*4; G.glClearDepthf.argtypes = [C.c_float]
d = E.eglGetDisplay(None); assert E.eglInitialize(d, None, None); assert E.eglBindAPI(0x30A0)
cfg, n = C.c_void_p(), C.c_int(); assert E.eglChooseConfig(d, (C.c_int*5)(0x3040, 0x40, 0x3033, 0, 0x3038), C.byref(cfg), 1, C.byref(n)) and n.value
ctx = E.eglCreateContext(d, cfg, None, (C.c_int*3)(0x3098, 3, 0x3038)); assert ctx and E.eglMakeCurrent(d, None, None, ctx), 'no context'
W, H = 640, 480
VS = '''#version 300 es
in highp vec2 at; uniform highp float z; uniform highp float limit; out mediump vec2 uv;
void main() { uv = at; highp vec4 p = vec4(at.x*%d.0, at.y*%d.0, z, 1.0); p.xy = p.xy*vec2(2.0/%d.0, 2.0/%d.0)-1.0; if (limit > 0.0) p.z = min(p.z, limit);
  p.w = 1.0/p.z; p.z = p.w; p.xy *= p.w; gl_Position = p; }''' % (W, H, W, H)
FS = '''#version 300 es
in mediump vec2 uv; out lowp vec4 c;
void main() { highp float w = gl_FragCoord.w*100000.0; gl_FragDepth = log2(1.0+w)/34.0; c = vec4(1.0, uv, 1.0); }'''
def shader(kind, text):
    s = G.glCreateShader(kind); p = C.c_char_p(text.encode()); G.glShaderSource(s, 1, C.byref(p), None); G.glCompileShader(s); ok = C.c_int(); G.glGetShaderiv(s, 0x8B81, C.byref(ok))
    log = C.create_string_buffer(2000); G.glGetShaderInfoLog(s, 2000, None, log); assert ok.value, log.value.decode(); return s
P = G.glCreateProgram(); G.glAttachShader(P, shader(0x8B31, VS)); G.glAttachShader(P, shader(0x8B30, FS)); G.glBindAttribLocation(P, 0, b'at'); G.glLinkProgram(P); G.glUseProgram(P)
f, t = C.c_uint(), (C.c_uint*2)(); G.glGenFramebuffers(1, C.byref(f)); G.glBindFramebuffer(0x8D40, f); G.glGenRenderbuffers(2, t)
for r, fmt, where in ((t[0], 0x8058, 0x8CE0), (t[1], 0x88F0, 0x821A)):
    G.glBindRenderbuffer(0x8D41, r); G.glRenderbufferStorage(0x8D41, fmt, W, H); G.glFramebufferRenderbuffer(0x8D40, where, 0x8D41, r)
assert G.glCheckFramebufferStatus(0x8D40) == 0x8CD5; G.glViewport(0, 0, W, H)
quad = (C.c_float*8)(.1, .1, .9, .1, .1, .9, .9, .9); b = C.c_uint(); G.glGenBuffers(1, C.byref(b)); G.glBindBuffer(0x8892, b); G.glBufferData(0x8892, 32, quad, 0x88E4); G.glVertexAttribPointer(0, 2, 0x1406, 0, 0, None); G.glEnableVertexAttribArray(0)
G.glEnable(0x0B71); G.glDepthFunc(0x0206)
if 'cull' in sys.argv: G.glEnable(0x0B44); G.glCullFace(0x0405)
def drawn(z, limit=0.):
    G.glClearColor(0., 0., 0., 1.); G.glClearDepthf(0.); G.glClear(0x4100); G.glUniform1f(G.glGetUniformLocation(P, b'z'), z); G.glUniform1f(G.glGetUniformLocation(P, b'limit'), limit); G.glDrawArrays(5, 0, 4)
    px = C.create_string_buffer(W*H*4); G.glFinish(); G.glReadPixels(0, 0, W, H, 0x1908, 0x1401, px); assert not G.glGetError(); return sum(x == 255 for x in px.raw[0::4])/(W*H*.64)
print(G.glGetString(0x1F01).decode(), '|', G.glGetString(0x1F02).decode())
row = [(k, drawn(2.**k)) for k in range(-20, 128)]
last = None
for k, share in row:
    if last is None or abs(share-last) > .001: print(f'z from 2^{k}: {share*100:.1f} % of the pixels')
    last = share
print('infinite:', f'{drawn(float("inf"))*100:.1f} %')
for l in (20, 24, 30, 40, 60): print(f'limited to 2^{l}: 2^100 {drawn(2.**100, 2.**l)*100:.1f} %, infinite {drawn(float("inf"), 2.**l)*100:.1f} %')
