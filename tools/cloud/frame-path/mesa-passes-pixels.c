/* SPDX-License-Identifier: GPL-2.0-or-later
 * Does a picture come out the same whether it is drawn in one pass or in several? When a program leaves a framebuffer
 * and comes back, the driver loads color, depth and stencil from memory again. On a Mali-G31 that lost tiles.
 * In every second scene the depth is cleared through a framebuffer of its own, as a Nintendo 64 emulator does.
 * Random scenes: big and small triangles, some through the camera, in a part of a larger framebuffer, some behind a scissor.
 * The control draws the same scene in one pass twice.
 *    cc -O2 -std=gnu11 mesa-passes-pixels.c -ldl -o mesa-passes-pixels
 *    LIBGL_DRIVERS_PATH=DRIVER ./mesa-passes-pixels [SCENES] [FIRST]       leaves with 1 if a picture is wrong
 * To find what a fault needs, LEAVE_OUT adds up what the scenes do without: 1 shaders with holes, 2 small scissors, 4 scissors
 * around everything, 8 floors and walls, 16 triangles from behind the camera, 32 large ones on the screen, 64 small ones,
 * 128 the cleared depth of its own, 256 more than one draw a pass, 512 any pass but the last. */
#include "mesa-pixels.h"

enum { DRAWS = 16, CORNERS = 18, MOST = 1024 * 1024 * 4 };
static const struct { int w, h, part_w, part_h; } sizes[] = {{384, 480, 384, 224}, {384, 224, 384, 224}, {640, 480, 640, 448}, {720, 480, 640, 480}, {1024, 1024, 512, 256}, {480, 272, 480, 272}, {512, 512, 480, 272}, {256, 256, 200, 100}};
enum { SIZES = sizeof sizes / sizeof *sizes, FORMATS = 3 };
static const GLenum formats[FORMATS] = {GL_DEPTH_COMPONENT24, GL_DEPTH24_STENCIL8, GL_DEPTH_COMPONENT16};
static GLuint made[SIZES][FORMATS], only_depth[SIZES][FORMATS], plain, holes, other;
static float corners[DRAWS][CORNERS][4];
static unsigned state, without;

static unsigned any(void) { state ^= state << 13; state ^= state >> 17; return state ^= state << 5; }
static float between(float a, float b) { return a + (b - a) * (any() % 65536 / 65535.f); }

/* A framebuffer, and a second one with nothing but the same depth. */
static void both(int s, int f)
{
    GLint depth;
    GLenum point = formats[f] == GL_DEPTH24_STENCIL8 ? GL_DEPTH_STENCIL_ATTACHMENT : GL_DEPTH_ATTACHMENT;
    made[s][f] = framebuffer(sizes[s].w, sizes[s].h, formats[f]);
    gGetIntegerv(GL_RENDERBUFFER_BINDING, &depth);
    gGenFramebuffers(1, &only_depth[s][f]);
    gBindFramebuffer(GL_FRAMEBUFFER, only_depth[s][f]);
    gFramebufferRenderbuffer(GL_FRAMEBUFFER, point, GL_RENDERBUFFER, depth);
    if (gCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) fail("framebuffer of depth");
}

static void leave(GLuint back, int w, int h)
{
    /* Without this the driver goes on with the draws it still holds, and reads nothing back. */
    gFinish();
    gBindFramebuffer(GL_FRAMEBUFFER, other);
    gDisable(GL_SCISSOR_TEST);
    gViewport(0, 0, 32, 32);
    gClear(GL_COLOR_BUFFER_BIT);
    gBindFramebuffer(GL_FRAMEBUFFER, back);
    gViewport(0, 0, w, h);
}

static void picture(unsigned seed, int size, int format, int away, GLubyte *to)
{
    int w = sizes[size].part_w, h = sizes[size].part_h;
    GLuint f = made[size][format];
    state = seed;
    int whole = any() % 2 && !(without & 4), last = any() % DRAWS;
    gBindFramebuffer(GL_FRAMEBUFFER, f);
    gViewport(0, 0, w, h);
    gDisable(GL_SCISSOR_TEST);
    gEnable(GL_DEPTH_TEST);
    gDepthFunc(GL_LESS);
    gDepthMask(1);
    gClearColor(.2f, .2f, .2f, 1);
    gClearDepthf(1);
    gClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    if (any() % 2 && away && !(without & 128)) {
        gFinish();
        gBindFramebuffer(GL_FRAMEBUFFER, only_depth[size][format]);
        gClear(GL_DEPTH_BUFFER_BIT);
        gBindFramebuffer(GL_FRAMEBUFFER, f);
    }
    for (int d = 0; d < DRAWS; d++) {
        int kind = any() % 4, cut = any() % 4 == 0 && !(without & 2), go = any() % 3 == 0, x = any() % (w / 2), y = any() % (h / 2);
        float cx = between(-1, 1), cy = between(-1, 1), z = between(1, 30), r = between(0, 1), g = between(0, 1), b = between(0, 1), tilt = between(-.5f, .5f);
        while (without >> kind & 8) kind = (kind + 1) % 4;
        if (without & 256) go = 1;
        if (without & 512) go = d == last;
        for (int c = 0; c < CORNERS; c++) {
            float *p = corners[d][c];
            if (kind == 0) {          /* a floor or a wall, from behind the camera to far away */
                float u = c % 3 == 1 ? 40 : -40, v = c % 3 == 2 ? 40 : -40;
                if (c / 3 & 1) u = -u, v = -v;
                p[0] = u; p[1] = d & 1 ? 1 + tilt * u : -1 - tilt * u; p[2] = v + z; p[3] = p[2];
                if (d & 2) { float s = p[0]; p[0] = p[1]; p[1] = s; }
            } else if (kind == 1) {   /* anything, a corner may lie behind the camera */
                p[0] = between(-50, 50); p[1] = between(-50, 50); p[2] = between(-10, 40); p[3] = p[2];
            } else {                  /* things on the screen, large and small */
                float s = kind == 2 ? 1.2f : .15f;
                p[2] = z + between(-.8f, .8f); p[3] = p[2]; p[0] = (cx + between(-s, s)) * p[3]; p[1] = (cy + between(-s, s)) * p[3];
            }
            p[2] -= 1;                /* nearest visible depth: half a unit before the camera */
        }
        if (away && go) leave(f, w, h);
        if (cut) { gEnable(GL_SCISSOR_TEST); gScissor(x, y, w / 2, h / 2); }
        else if (whole) { gEnable(GL_SCISSOR_TEST); gScissor(0, 0, w, h); } else gDisable(GL_SCISSOR_TEST);
        GLuint p = d % 5 == 4 && !(without & 1) ? holes : plain;
        gUseProgram(p);
        gUniform4f(gGetUniformLocation(p, "c"), r, g, b, 1);
        gVertexAttribPointer(0, 4, GL_FLOAT, 0, 0, corners[d]);
        gEnableVertexAttribArray(0);
        gDrawArrays(GL_TRIANGLES, 0, kind == 0 ? 6 : CORNERS);
    }
    gDisable(GL_SCISSOR_TEST);
    gReadPixels(0, 0, sizes[size].w, sizes[size].h, GL_RGBA, GL_UNSIGNED_BYTE, to);
    if (gGetError()) fail("OpenGL error");
}

int main(int argc, char **argv)
{
    static GLubyte control[MOST], again[MOST], got[MOST];
    int scenes = argc > 1 ? atoi(argv[1]) : 400, first = argc > 2 ? atoi(argv[2]) : 1;
    int bad[SIZES][FORMATS] = {{0}}, scene[SIZES][FORMATS] = {{0}}, off[SIZES][FORMATS] = {{0}};
    without = getenv("LEAVE_OUT") ? atoi(getenv("LEAVE_OUT")) : 0;
    if ((without & 120) == 120) fail("nothing left to draw");
    start();
    other = framebuffer(32, 32, 0);
    plain = program("#version 300 es\nlayout(location = 0) in vec4 at;\nvoid main() { gl_Position = at; }\n",
        "#version 300 es\nprecision highp float;\nuniform vec4 c;\nout vec4 o;\nvoid main() { o = c; }\n");
    holes = program("#version 300 es\nlayout(location = 0) in vec4 at;\nvoid main() { gl_Position = at; }\n",
        "#version 300 es\nprecision highp float;\nuniform vec4 c;\nout vec4 o;\nvoid main() {\n    ivec2 s = ivec2(gl_FragCoord.xy) / 8;\n    if ((s.x + s.y) % 3 != 0) discard;\n    o = c;\n}\n");
    for (int s = 0; s < SIZES; s++) for (int f = 0; f < FORMATS; f++) both(s, f);
    for (int n = first; n < first + scenes; n++) {
        int s = n % SIZES, f = n / SIZES % FORMATS, count = 0, bytes = sizes[s].w * sizes[s].h * 4;
        unsigned seed = n * 2654435761u | 1;
        picture(seed, s, f, 0, control);
        picture(seed, s, f, 0, again);
        picture(seed, s, f, 1, got);
        off[s][f] += memcmp(control, again, bytes) != 0;
        for (int i = 0; i < bytes; i += 4) count += memcmp(got + i, control + i, 4) != 0;
        if (count && !bad[s][f]) scene[s][f] = n;
        bad[s][f] += count;
    }
    for (int s = 0; s < SIZES; s++)
        for (int f = 0; f < FORMATS; f++) {
            char name[120];
            snprintf(name, sizeof name, "%dx%d of %dx%d, depth %s, first wrong scene %d", sizes[s].part_w, sizes[s].part_h, sizes[s].w, sizes[s].h, f == 0 ? "24" : f == 1 ? "24 and stencil" : "16", scene[s][f]);
            verdict(name, bad[s][f], off[s][f]);
        }
    return finish();
}
