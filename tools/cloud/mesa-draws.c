// SPDX-License-Identifier: GPL-2.0-or-later
/* What a draw costs the processor in the OpenGL ES driver, in the ways our emulators and ports draw.
 *   mesa-draws client|stream|map|port|block PICTURES DRAWS   prints ms of processor time a picture (own thread)
 * client  vertices and indices from the program's own memory, uniforms and textures between draws (Nintendo 64)
 * stream  one glBufferData for a picture's vertices and indices, then many small draws (Dreamcast)
 * map     a mapped buffer written at once, then many small draws (PSP)
 * port    like stream, but the program doesn't say which vertices a draw uses, so the driver has to look
 * block   like map, but the constants lie in a buffer too (uniform blocks: Saturn, newer engines)
 * Each picture goes to its own texture and ends in glFlush. No window. Links nothing but the C library. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define EGL_CALLS(X) X(GetPlatformDisplay) X(Initialize) X(BindAPI) X(ChooseConfig) X(CreateContext) X(MakeCurrent)
#define GL_CALLS(X) X(GetString) X(GetError) X(GenTextures) X(BindTexture) X(TexParameteri) X(TexImage2D) X(TexSubImage2D) X(ActiveTexture) \
    X(GenFramebuffers) X(BindFramebuffer) X(FramebufferTexture2D) X(CheckFramebufferStatus) X(GenRenderbuffers) X(BindRenderbuffer) \
    X(RenderbufferStorage) X(FramebufferRenderbuffer) X(CreateShader) X(ShaderSource) X(CompileShader) X(GetShaderiv) X(CreateProgram) \
    X(AttachShader) X(LinkProgram) X(GetProgramiv) X(UseProgram) X(BindAttribLocation) X(GetUniformLocation) X(Uniform1i) X(Uniform1f) \
    X(Uniform4f) X(Uniform4fv) X(UniformMatrix4fv) X(VertexAttribPointer) X(EnableVertexAttribArray) X(Viewport) X(Scissor) X(DrawElements) \
    X(DrawRangeElements) X(GenBuffers) X(BindBuffer) X(BufferData) X(MapBufferRange) X(UnmapBuffer) X(FlushMappedBufferRange) X(BindBufferRange) \
    X(Enable) X(Disable) X(BlendFunc) X(BlendFuncSeparate) X(DepthFunc) X(DepthMask) X(CullFace) X(Clear) X(ClearColor) X(Flush) X(Finish) X(ReadPixels)
#define D(n) static __typeof__(egl##n) *e##n;
EGL_CALLS(D)
#undef D
#define D(n) static __typeof__(gl##n) *g##n;
GL_CALLS(D)
#undef D

struct vertex { float pos[4], uv[2]; uint8_t color[4], fog[4]; };
static uint32_t state = 2463534242u;
static uint32_t any(uint32_t below) { state ^= state << 13; state ^= state >> 17; state ^= state << 5; return state % below; }
static double used(void) { struct timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void die(const char *what) { fprintf(stderr, "%s\n", what); exit(2); }

static GLuint shader(GLenum kind, const char *text)
{
    GLuint s = gCreateShader(kind);
    GLint ok;
    gShaderSource(s, 1, &text, 0);
    gCompileShader(s);
    gGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) die("shader");
    return s;
}

static GLuint program(int textured, int fog, int block)
{
    char text[1024];
    const char *in = "layout(std140) uniform Block { highp mat4 m; highp vec4 scale[4]; highp vec4 prim, env; highp float cut; };";
    GLuint p = gCreateProgram();
    GLint ok;
    snprintf(text, sizeof text, "#version 300 es\nin vec4 pos; in vec2 uv; in vec4 color; in vec4 fog; %s"
        "out vec2 t; out vec4 c; out vec4 f; void main() { gl_Position = m * pos; t = uv * scale[0].xy + scale[1].zw; c = color * scale[2]; f = fog; }",
        block ? in : "uniform mat4 m; uniform vec4 scale[4];");
    gAttachShader(p, shader(GL_VERTEX_SHADER, text));
    snprintf(text, sizeof text, "#version 300 es\nprecision mediump float; in vec2 t; in vec4 c; in vec4 f; uniform sampler2D a, b; %s"
        "out vec4 o; void main() { vec4 x = c; %s x = x * prim + env; %s if (x.a < cut) discard; o = x; }",
        block ? in : "uniform vec4 prim, env; uniform float cut;", textured == 2 ? "x *= mix(texture(a, t), texture(b, t), c.a);" : textured ? "x *= texture(a, t);" : "",
        fog ? "x.rgb = mix(x.rgb, env.rgb, f.a);" : "");
    gAttachShader(p, shader(GL_FRAGMENT_SHADER, text));
    gBindAttribLocation(p, 0, "pos");
    gBindAttribLocation(p, 1, "uv");
    gBindAttribLocation(p, 2, "color");
    gBindAttribLocation(p, 3, "fog");
    gLinkProgram(p);
    gGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok) die("program");
    return p;
}

int main(int argc, char **argv)
{
    enum { client, stream, map, port, block } way = client;
    if (argc > 1) way = !strcmp(argv[1], "client") ? client : !strcmp(argv[1], "stream") ? stream : !strcmp(argv[1], "port") ? port : !strcmp(argv[1], "block") ? block : map;
    int pictures = argc > 2 ? atoi(argv[2]) : 60, draws = argc > 3 ? atoi(argv[3]) : 800;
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

    GLuint tex[40], target[3], depth, frame[3], prog[6], buf[8];
    GLint u[6][8];
    static const char *names[8] = {"m", "scale", "prim", "env", "cut", "a", "b", "none"};
    static uint8_t dots[64 * 64 * 4];
    for (unsigned i = 0; i < sizeof dots; ++i) dots[i] = any(256);
    gGenTextures(40, tex);
    for (int i = 0; i < 40; ++i) {
        gBindTexture(GL_TEXTURE_2D, tex[i]);
        gTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 32 << (i & 1), 32 << (i >> 1 & 1), 0, GL_RGBA, GL_UNSIGNED_BYTE, dots);
        gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, i & 4 ? GL_LINEAR : GL_NEAREST);
        gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, i & 8 ? GL_REPEAT : GL_CLAMP_TO_EDGE);
    }
    gGenTextures(3, target);
    gGenFramebuffers(3, frame);
    for (int i = 0; i < 3; ++i) {
        gBindTexture(GL_TEXTURE_2D, target[i]);
        gTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 640, 480, 0, GL_RGBA, GL_UNSIGNED_BYTE, 0);
        gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        gGenRenderbuffers(1, &depth);
        gBindRenderbuffer(GL_RENDERBUFFER, depth);
        gRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, 640, 480);
        gBindFramebuffer(GL_FRAMEBUFFER, frame[i]);
        gFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, target[i], 0);
        gFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, depth);
        if (gCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) die("target");
    }
    for (int i = 0; i < 6; ++i) {
        prog[i] = program(i % 3, i / 3, way == block);
        gUseProgram(prog[i]);
        for (int k = 0; k < 7; ++k) u[i][k] = gGetUniformLocation(prog[i], names[k]);
        gUniform1i(u[i][5], 0);
        gUniform1i(u[i][6], 1);
    }
    gGenBuffers(8, buf);
    for (int i = 0; i < 4; ++i) gEnableVertexAttribArray(i);

    enum { most = 24 };
    struct vertex *v = malloc(sizeof *v * draws * most);
    uint16_t *ix = malloc(sizeof *ix * draws * most * 3);
    float m[16] = {[0] = 1, [5] = 1, [10] = 1, [15] = 1}, four[16] = {1, 1, 0, 0, 1, 1, 0, 0, 1, 1, 1, 1};
    double begin = 0;
    enum { room = 256 };   /* a block, as far apart as the driver asks for */
    char *blocks = malloc(draws * room);
    for (int f = 0; f < pictures + 10; ++f) {
        if (f == 10) begin = used();   /* the first pictures compile and make room */
        state = 88172645u + f;
        /* the program's own work: vertices */
        int at[draws + 1], first[draws + 1], count[draws];
        at[0] = first[0] = 0;
        for (int i = 0; i < draws; ++i) {
            int k = 4 + any(most - 3), t = 0;
            if (way != client && (at[i] & 0xffff) + k > 0xffff) at[i] = (at[i] | 0xffff) + 1;
            for (int j = 0; j < k; ++j) {
                struct vertex *q = v + at[i] + j;
                q->pos[0] = (int)any(2000) / 1000.f - 1; q->pos[1] = (int)any(2000) / 1000.f - 1; q->pos[2] = any(1000) / 1000.f; q->pos[3] = 1;
                q->uv[0] = any(64); q->uv[1] = any(64);
                memset(q->color, 255 - j, 8);
            }
            for (int j = 2; j < k; ++j, t += 3) {
                int from = way == client ? 0 : at[i] & 0xffff;
                ix[first[i] + t] = from + j - 2; ix[first[i] + t + 1] = from + j - 1; ix[first[i] + t + 2] = from + j;
            }
            at[i + 1] = at[i] + k; first[i + 1] = first[i] + t; count[i] = t;
        }
        gBindFramebuffer(GL_FRAMEBUFFER, frame[f % 3]);
        gViewport(0, 0, 640, 480);
        gDisable(GL_SCISSOR_TEST);
        gDepthMask(GL_TRUE);
        gClearColor(0, 0, 0, 1);
        gClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        gEnable(GL_DEPTH_TEST);
        gEnable(GL_SCISSOR_TEST);
        gBindBuffer(GL_ARRAY_BUFFER, way == client ? 0 : buf[way >= map && way != port ? f % 3 : 0]);
        gBindBuffer(GL_ELEMENT_ARRAY_BUFFER, way == client ? 0 : buf[way >= map && way != port ? 3 + f % 3 : 1]);
        if (way == stream || way == port) {
            gBufferData(GL_ARRAY_BUFFER, sizeof *v * at[draws], v, GL_STREAM_DRAW);
            gBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof *ix * first[draws], ix, GL_STREAM_DRAW);
        } else if (way != client) {
            gBufferData(GL_ARRAY_BUFFER, sizeof *v * draws * most, 0, GL_STREAM_DRAW);
            memcpy(gMapBufferRange(GL_ARRAY_BUFFER, 0, sizeof *v * at[draws], GL_MAP_WRITE_BIT | GL_MAP_INVALIDATE_BUFFER_BIT), v, sizeof *v * at[draws]);
            gUnmapBuffer(GL_ARRAY_BUFFER);
            gBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof *ix * first[draws], ix, GL_STREAM_DRAW);
        }
        if (way == block) {   /* the constants of the whole picture first, a draw then says where its own are */
            for (int i = 0; i < draws; ++i) {
                float *b = (float *)(blocks + i * room);
                memcpy(b, m, sizeof m); memcpy(b + 16, four, sizeof four);
                b[32] = 1; b[33] = any(4) / 4.f; b[34] = b[35] = 1; b[36] = b[37] = 0; b[38] = any(4) / 4.f; b[39] = 0; b[40] = any(4) / 8.f;
            }
            gBindBuffer(GL_UNIFORM_BUFFER, buf[6]);
            gBufferData(GL_UNIFORM_BUFFER, draws * room, blocks, GL_STREAM_DRAW);
        }
        int p = 0;
        for (int i = 0; i < draws; ++i) {
            if (!i && way == block) gBindBufferRange(GL_UNIFORM_BUFFER, 0, buf[6], 0, 41 * 4);
            if (!i || !any(6)) {
                p = any(6);
                gUseProgram(prog[p]);
                if (way != block) {
                    gUniformMatrix4fv(u[p][0], 1, GL_FALSE, m);
                    gUniform4fv(u[p][1], 4, four);
                }
            }
            if (way == block && any(2)) gBindBufferRange(GL_UNIFORM_BUFFER, 0, buf[6], i * room, 41 * 4);
            if (!any(3)) {
                gActiveTexture(GL_TEXTURE0);
                gBindTexture(GL_TEXTURE_2D, tex[any(40)]);
            }
            if (!any(8)) {
                gActiveTexture(GL_TEXTURE1);
                gBindTexture(GL_TEXTURE_2D, tex[any(40)]);
            }
            if (way != block) {
                if (!any(3)) gUniform4f(u[p][2], 1, any(4) / 4.f, 1, 1);
                if (!any(4)) gUniform4f(u[p][3], 0, 0, any(4) / 4.f, 0);
                if (!any(8)) gUniform1f(u[p][4], any(4) / 8.f);
            }
            if (!any(6)) {
                if (any(2)) { gEnable(GL_BLEND); gBlendFunc(GL_SRC_ALPHA, any(2) ? GL_ONE : GL_ONE_MINUS_SRC_ALPHA); } else gDisable(GL_BLEND);
            }
            if (!any(8)) gDepthMask(any(2));
            if (!any(10)) gDepthFunc(any(2) ? GL_LEQUAL : GL_ALWAYS);
            if (!any(10)) gScissor(any(100), any(100), 400, 300);
            if (!any(12)) { if (any(2)) { gEnable(GL_CULL_FACE); gCullFace(any(2) ? GL_BACK : GL_FRONT); } else gDisable(GL_CULL_FACE); }
            if (!any(200)) {
                gActiveTexture(GL_TEXTURE0);
                gBindTexture(GL_TEXTURE_2D, tex[i % 40]);
                gTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 32, 32, GL_RGBA, GL_UNSIGNED_BYTE, dots);
            }
            const char *b = way == client ? (const char *)(v + at[i]) : (const char *)0 + (at[i] & ~0xffff) * sizeof *v;
            if (way == client || !i || at[i] >> 16 != at[i - 1] >> 16) {
                gVertexAttribPointer(0, 4, GL_FLOAT, GL_FALSE, sizeof *v, b);
                gVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, sizeof *v, b + 16);
                gVertexAttribPointer(2, 4, GL_UNSIGNED_BYTE, GL_TRUE, sizeof *v, b + 24);
                gVertexAttribPointer(3, 4, GL_UNSIGNED_BYTE, GL_TRUE, sizeof *v, b + 28);
            }
            const uint16_t *from = way == client ? ix + first[i] : (const uint16_t *)0 + first[i];
            unsigned low = way == client ? 0 : at[i] & 0xffff;
            if (way != port) gDrawRangeElements(GL_TRIANGLES, low, low + at[i + 1] - at[i] - 1, count[i], GL_UNSIGNED_SHORT, from);
            else gDrawElements(GL_TRIANGLES, count[i], GL_UNSIGNED_SHORT, from);
        }
        gFlush();
    }
    double end = used();
    gFinish();
    if (gGetError()) die("an error");
    printf("%s: %d pictures of %d draws, %.3f ms a picture, %.2f us a draw\n", argc > 1 ? argv[1] : "map", pictures, draws, (end - begin) / pictures, (end - begin) * 1e3 / pictures / draws);
    if (getenv("MAPS")) {   /* where the libraries lie, for a count of instructions by function */
        FILE *in = fopen("/proc/self/maps", "r"), *to = fopen(getenv("MAPS"), "w");
        for (int k; in && to && (k = getc(in)) != EOF; putc(k, to));
        if (to) fclose(to);
    }
    return 0;
}
