/* SPDX-License-Identifier: GPL-2.0-or-later
 * Is depth (and stencil) still right when a program leaves a framebuffer and comes back to draw more? The driver then
 * reads both back from memory before the first draw. Mesa 24.0.9 asks a Mali-G31 for that in a mode which only later
 * chips know (upstream 13b35a3c9c3). The control draws the same without leaving.
 *    cc -O2 -std=gnu11 mesa-depth-reload-pixels.c -ldl -o mesa-depth-reload-pixels
 *    LIBGL_DRIVERS_PATH=DRIVER ./mesa-depth-reload-pixels       leaves with 1 if a picture is wrong */
#include "mesa-pixels.h"

enum { SQUARE = 8 };
static GLuint flat, board, other;

static void draw(GLuint p, float z, float r, float g, float b)
{
    gUseProgram(p);
    gUniform1f(gGetUniformLocation(p, "z"), z);
    gUniform4f(gGetUniformLocation(p, "c"), r, g, b, 1);
    gDrawArrays(GL_TRIANGLES, 0, 3);
}

static int square(int x, int y) { return (x / SQUARE + y / SQUARE) & 1; }
static unsigned near_far(int x, int y) { return square(x, y) ? 0x0000ff : 0x00ff00; }
/* The corner is drawn over in the second pass, the rest only in the third. */
static unsigned corner(int x, int y) { return square(x, y) ? 0x0000ff : x < 24 && y < 24 ? 0xffff00 : 0x00ff00; }

static void leave(int yes, GLuint back, int w, int h)
{
    if (!yes) return;
    /* Without this the driver goes on with the draws it still holds, and reads nothing back. */
    gFinish();
    gBindFramebuffer(GL_FRAMEBUFFER, other);
    gViewport(0, 0, 32, 32);
    gClear(GL_COLOR_BUFFER_BIT);
    gBindFramebuffer(GL_FRAMEBUFFER, back);
    gViewport(0, 0, w, h);
}

/* kind 0: plain; 1: a small part first, then all; 2: the stencil is cleared while depth has to stay;
 * 3: the stencil has to stay, not depth */
static int picture(int away, int w, int h, GLenum format, int kind)
{
    static GLuint made[8];
    static int size[8], count;
    GLuint f = 0;
    int id = w * 100000 + h * 10 + (format == GL_DEPTH24_STENCIL8);
    for (int i = 0; i < count; i++)
        if (size[i] == id) f = made[i];
    if (!f) {
        if (count == 8) fail("too many sizes");
        f = made[count] = framebuffer(w, h, format);
        size[count++] = id;
    }
    gBindFramebuffer(GL_FRAMEBUFFER, f);
    gViewport(0, 0, w, h);
    gDisable(GL_SCISSOR_TEST);
    gDisable(GL_STENCIL_TEST);
    gEnable(GL_DEPTH_TEST);
    gDepthMask(1);
    gDepthFunc(GL_ALWAYS);
    gClearColor(0, 0, 0, 1);
    gClearDepthf(1);
    gClearStencil(0);
    gClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
    if (kind == 3) {
        gEnable(GL_STENCIL_TEST);
        gStencilFunc(GL_ALWAYS, 1, 255);
        gStencilOp(GL_KEEP, GL_KEEP, GL_REPLACE);
    }
    draw(board, -.5f, 0, 0, 1);
    leave(away, f, w, h);
    if (kind == 2) {
        gClearStencil(3);
        gClear(GL_STENCIL_BUFFER_BIT);
        gEnable(GL_STENCIL_TEST);
        gStencilFunc(GL_EQUAL, 3, 255);
        gStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    }
    if (kind == 3) {
        gClear(GL_DEPTH_BUFFER_BIT);
        gStencilFunc(GL_EQUAL, 0, 255);
        gStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    }
    gDepthFunc(GL_LESS);
    if (kind == 1) {
        gEnable(GL_SCISSOR_TEST);
        gScissor(0, 0, 24, 24);
        draw(flat, 0, 1, 1, 0);
        gDisable(GL_SCISSOR_TEST);
        leave(away, f, w, h);
    }
    /* Many draws, the first ones hidden or painted over: a late depth shows in any of them. */
    for (int i = 0; i < 6; i++)
        draw(flat, kind == 1 ? .1f : .4f - i * .05f, i < 5 && kind != 1, 1, 0);
    return look(w, h, kind == 1 ? corner : near_far, 0);
}

int main(void)
{
    static const struct { int w, h; } sizes[] = {{128, 128}, {100, 60}, {720, 480}, {960, 544}};
    static const char *const names[] = {"depth", "depth, a corner first", "depth beside a cleared stencil", "stencil beside a cleared depth"};
    start();
    other = framebuffer(32, 32, 0);
    flat = program(WHOLE, "#version 300 es\nprecision highp float;\nuniform vec4 c;\nout vec4 o;\nvoid main() { o = c; }\n");
    board = program(WHOLE, "#version 300 es\nprecision highp float;\nuniform vec4 c;\nout vec4 o;\nvoid main() {\n"
        "    ivec2 s = ivec2(gl_FragCoord.xy) / 8;\n    if (((s.x + s.y) & 1) == 0) discard;\n    o = c;\n}\n");
    for (int round = 0; round < 3; round++)
        for (unsigned s = 0; s < sizeof sizes / sizeof *sizes; s++)
            for (int kind = 0; kind < 5; kind++) {
                char name[99];
                GLenum format = kind == 4 ? GL_DEPTH_COMPONENT16 : GL_DEPTH24_STENCIL8;
                snprintf(name, sizeof name, "%d %dx%d %s", round, sizes[s].w, sizes[s].h, kind == 4 ? "depth of 16 bits" : names[kind]);
                int without = picture(0, sizes[s].w, sizes[s].h, format, kind % 4);
                verdict(name, picture(1, sizes[s].w, sizes[s].h, format, kind % 4), without);
            }
    return finish();
}
