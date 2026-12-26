// SPDX-License-Identifier: GPL-2.0-or-later
/* Calls every built-in function of the shading language with some 90 kinds of arguments, to compare two builds of the OpenGL ES driver.
 *   BIFROST_MESA_DEBUG=shaders mesa-all-builtins NAMES PART PARTS >out    NAMES: a file with a name a line. Every PARTS-th name from PART on.
 * Prints whether each call compiles, what the compiler says about it (the candidates too), and with the variable set the machine code.
 * The outputs of both builds have to be the same. No window. Links nothing but the C library. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define EGL_CALLS(X) X(GetPlatformDisplay) X(Initialize) X(BindAPI) X(ChooseConfig) X(CreateContext) X(MakeCurrent)
#define GL_CALLS(X) X(GenTextures) X(BindTexture) X(TexImage2D) X(TexParameteri) X(GenFramebuffers) X(BindFramebuffer) X(FramebufferTexture2D) \
    X(CreateShader) X(ShaderSource) X(CompileShader) X(GetShaderiv) X(GetShaderInfoLog) X(DeleteShader) X(CreateProgram) X(AttachShader) X(LinkProgram) \
    X(GetProgramiv) X(GetProgramInfoLog) X(UseProgram) X(DeleteProgram) X(Viewport) X(DrawArrays) X(Finish)
#define D(n) static __typeof__(egl##n) *e##n;
EGL_CALLS(D)
#undef D
#define D(n) static __typeof__(gl##n) *g##n;
GL_CALLS(D)
#undef D

static void die(const char *what) { fprintf(stderr, "%s\n", what); exit(2); }

int main(int argc, char **argv)
{
    if (argc < 4) die("mesa-all-builtins NAMES PART PARTS");
    
    void *egl = dlopen("libEGL.so.1", RTLD_NOW), *gl = dlopen("libGLESv2.so.2", RTLD_NOW);
    if (!egl || !gl) die("no EGL");
#define G(n) if (!(e##n = dlsym(egl, "egl" #n))) die("egl" #n);
    EGL_CALLS(G)
#undef G
#define G(n) if (!(g##n = dlsym(gl, "gl" #n))) die("gl" #n);
    GL_CALLS(G)
#undef G
    EGLDisplay d = eGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, 0);
    EGLint n, want[] = {EGL_SURFACE_TYPE, 0, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_NONE}, three[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
    EGLConfig c;
    if (!eInitialize(d, 0, 0) || !eBindAPI(EGL_OPENGL_ES_API) || !eChooseConfig(d, want, &c, 1, &n) || !n) die("display");
    EGLContext x = eCreateContext(d, c, EGL_NO_CONTEXT, three);
    if (!x || !eMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, x)) die("context");
    GLuint tex, frame;
    gGenTextures(1, &tex);
    gBindTexture(GL_TEXTURE_2D, tex);
    gTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 64, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
    gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    gGenFramebuffers(1, &frame);
    gBindFramebuffer(GL_FRAMEBUFFER, frame);
    gFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
    gViewport(0, 0, 64, 64);


    static const char *const tuples[] = {"", "f", "v2", "v3", "v4", "i", "iv2", "iv4", "u", "uv2", "uv4", "bv4", "bv2", "m4", "m3", "m2", "f, f", "v2, v2", "v3, v3", "v4, v4", "v4, f", "f, v4", "v2, v3",
        "i, i", "iv4, iv4", "uv4, uv4", "iv4, i, i", "uv4, i, i", "iv4, iv4, i, i", "f, i", "v4, iv4", "f, f, f", "v4, v4, v4", "v4, v4, f", "f, f, v4", "v3, v3, f", "v4, v4, bv4", "m4, m4", "m3, m3", "uv2, uv2, uv2, uv2",
        "s2, v2", "s2, v2, f", "s2, v2, iv2", "s2, v2, f, iv2", "s2, v2, iv2, f", "s2, v2, v2, v2", "s2, v2, v2, v2, iv2", "s2, v3", "s2, v3, f", "s2, v4", "s2, v4, f", "s2, iv2, i", "s2, iv2, i, iv2", "s2, i", "s2, v2, i", "s2",
        "sc, v3", "sc, v3, f", "sc, i", "sc, v3, i", "sc, v3, v3, v3", "s3, v3", "s3, v3, f", "s3, iv3, i", "s3, i", "s3, v4", "sa, v3", "sa, v3, f", "sa, iv3, i", "sa, i", "sh, v3", "sh, v3, f", "sh, v2, f", "sh, v4", "ha, v4", "ha, v4, f", "hc, v4", "hc, v4, f", "is, v2", "us, v2", "is, iv2, i",
        "v4.x, v4", "ac", "im, iv2", "im, iv2, v4", "im", "ii, iv2, i", "ii, iv2, i, i"};
    static const char *const ends[] = {"", ", 0, 0", ", 0"}, *const heads[] = {
        "#version 310 es\n#extension GL_OES_texture_cube_map_array : enable\n#extension GL_OES_shader_image_atomic : enable\n#extension GL_KHR_blend_equation_advanced : enable\n#extension GL_EXT_shader_framebuffer_fetch : enable\nprecision highp float; precision highp int; precision highp sampler3D; precision highp sampler2DArray; precision highp sampler2DShadow; precision highp sampler2DArrayShadow; precision highp samplerCubeShadow; precision highp isampler2D; precision highp usampler2D; precision highp image2D; precision highp iimage2D;"
        "flat in ivec4 I; flat in uvec4 U; in vec4 V, W; uniform sampler2D s2; uniform samplerCube sc; uniform sampler3D s3; uniform sampler2DArray sa; uniform sampler2DShadow sh; uniform sampler2DArrayShadow ha; uniform samplerCubeShadow hc; uniform isampler2D is; uniform usampler2D us; layout(rgba8, binding = 0) uniform readonly highp image2D im; layout(r32i, binding = 1) uniform highp iimage2D ii; layout(binding = 0) uniform atomic_uint ac; layout(location = 0) out vec4 o;"
        "void main() { vec4 v4 = V; vec3 v3 = W.yzw; vec2 v2 = V.zy + W.xy; float f = V.x; ivec4 iv4 = I; ivec3 iv3 = I.yzw; ivec2 iv2 = I.xy; int i = I.z; uvec4 uv4 = U; uvec2 uv2 = U.xy; uint u = U.w; bvec4 bv4 = lessThan(V, W); bvec2 bv2 = bv4.xy; mat4 m4 = mat4(V, W, V + W, V * W); mat3 m3 = mat3(m4); mat2 m2 = mat2(m4);",
        "#version 100\n#extension GL_OES_standard_derivatives : enable\n#extension GL_EXT_shader_texture_lod : enable\n#extension GL_OES_texture_3D : enable\n#extension GL_EXT_shadow_samplers : enable\nprecision highp float; varying vec4 V, W; uniform sampler2D s2; uniform samplerCube sc;\n#define o gl_FragColor\n"
        "void main() { vec4 v4 = V; vec3 v3 = W.yzw; vec2 v2 = V.zy + W.xy; float f = V.x; int i = 1; bvec4 bv4 = lessThan(V, W); bvec2 bv2 = bv4.xy; mat4 m4 = mat4(V, W, V + W, V * W); mat3 m3 = mat3(m4); mat2 m2 = mat2(V);"};
    static const char *const vertex[] = {"#version 310 es\nin vec4 p; flat out ivec4 I; flat out uvec4 U; out vec4 V, W; void main() { gl_Position = p; I = ivec4(p); U = uvec4(p); V = p; W = p.yzwx; }",
        "#version 100\nattribute vec4 p; varying vec4 V, W; void main() { gl_Position = p; V = p; W = p.yzwx; }"};
    FILE *in = fopen(argv[1], "r");
    char name[128], text[4096], log[2048];
    int part = atoi(argv[2]), parts = atoi(argv[3]), at = 0, tried = 0, good = 0;
    while (fscanf(in, "%127s", name) == 1) {
        if (at++ % parts != part) continue;
        for (int h = 0; h < 2; h++)
            for (unsigned t = 0; t < sizeof tuples / sizeof *tuples; t++) {
                GLint ok = 0;
                GLuint s = 0;
                for (int k = 0; k < 3 && !ok; k++) {
                    const char *src = text;
                    snprintf(text, sizeof text, "%s o = vec4(%s(%s)%s); }\n", heads[h], name, tuples[t], ends[k]);
                    gShaderSource(s = gCreateShader(GL_FRAGMENT_SHADER), 1, &src, 0);
                    gCompileShader(s);
                    gGetShaderiv(s, GL_COMPILE_STATUS, &ok);
                    gGetShaderInfoLog(s, sizeof log, 0, log);
                    tried++;
                    if (!ok) gDeleteShader(s);
                }
                printf("== %d %s(%s) %d\n%s", h, name, tuples[t], ok, log);
                if (!ok) continue;
                GLuint p = gCreateProgram(), v = gCreateShader(GL_VERTEX_SHADER);
                gShaderSource(v, 1, &vertex[h], 0);
                gCompileShader(v);
                gAttachShader(p, v), gAttachShader(p, s);
                gLinkProgram(p);
                gGetProgramiv(p, GL_LINK_STATUS, &ok);
                if (!ok) { gGetProgramInfoLog(p, sizeof log, 0, log); printf("link: %s\n", log); } else {
                    good++;
                }
                gDeleteShader(s), gDeleteShader(v), gDeleteProgram(p);
            }
    }
    printf("%d tried, %d drawn\n", tried, good);
    fflush(stdout);
    _Exit(0);
}
