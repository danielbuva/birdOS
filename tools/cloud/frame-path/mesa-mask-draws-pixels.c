/* SPDX-License-Identifier: GPL-2.0-or-later
 * Draws that write only depth or stencil, as shadow volumes do, right after draws whose fragment program decides late
 * whether a pixel exists. Mesa 24.0.9 lets the first kind overtake the second when its test always passes (upstream
 * 79517d8a65f). The control finishes each draw before the next.
 *    cc -O2 -std=gnu11 mesa-mask-draws-pixels.c -ldl -o mesa-mask-draws-pixels
 *    LIBGL_DRIVERS_PATH=DRIVER ./mesa-mask-draws-pixels       leaves with 1 if a picture is wrong */
#include "mesa-pixels.h"

enum { SIDE = 256 };
static GLuint flat, slow;

static unsigned green(int x, int y) { return (void)x, (void)y, 0x00ff00; }

static void draw(int apart, GLuint p, float z, float r, float g, float b)
{
    gUseProgram(p);
    gUniform1f(gGetUniformLocation(p, "z"), z);
    gUniform4f(gGetUniformLocation(p, "c"), r, g, b, 1);
    if (p == slow) gUniform1i(gGetUniformLocation(p, "turns"), 60);
    gDrawArrays(GL_TRIANGLES, 0, 3);
    if (apart) gFinish();
}

static void begin(void)
{
    gColorMask(1, 1, 1, 1);
    gDepthMask(1);
    gDisable(GL_STENCIL_TEST);
    gDisable(GL_DEPTH_TEST);
    gClearColor(0, 0, 1, 1);
    gClearDepthf(1);
    gClearStencil(0);
    gClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT);
}

/* The slow draw sets the stencil to 1, the mask draw to 2: 2 must stay. */
static int stencil(int apart)
{
    begin();
    for (int i = 0; i < 4; i++) {
        gEnable(GL_STENCIL_TEST);
        gStencilOp(GL_KEEP, GL_KEEP, GL_REPLACE);
        gStencilFunc(GL_ALWAYS, 1, 255);
        draw(apart, slow, 0, 1, 0, 0);
        gColorMask(0, 0, 0, 0);
        gStencilFunc(GL_ALWAYS, 2, 255);
        draw(apart, flat, 0, 1, 0, 0);
        gColorMask(1, 1, 1, 1);
    }
    gStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    gStencilFunc(GL_EQUAL, 2, 255);
    draw(apart, flat, 0, 0, 1, 0);
    return look(SIDE, SIDE, green, 0);
}

/* As a volume: each slow draw counts up, each mask draw turns all bits over. */
static int count(int apart)
{
    begin();
    gEnable(GL_STENCIL_TEST);
    for (int i = 0; i < 4; i++) {
        gStencilFunc(GL_ALWAYS, 0, 255);
        gStencilOp(GL_KEEP, GL_KEEP, GL_INCR);
        draw(apart, slow, 0, 1, 0, 0);
        gColorMask(0, 0, 0, 0);
        gStencilOp(GL_KEEP, GL_KEEP, GL_INVERT);
        draw(apart, flat, 0, 1, 0, 0);
        gColorMask(1, 1, 1, 1);
    }
    /* 0, up 1, turned 254, up 255, turned 0: twice */
    gStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    gStencilFunc(GL_EQUAL, 0, 255);
    draw(apart, flat, 0, 0, 1, 0);
    return look(SIDE, SIDE, green, 0);
}

/* The slow draw is near, the mask draw far: what is drawn between them must show. */
static int depth(int apart)
{
    begin();
    gEnable(GL_DEPTH_TEST);
    gDepthFunc(GL_ALWAYS);
    for (int i = 0; i < 4; i++) {
        draw(apart, slow, -.5f, 1, 0, 0);
        gColorMask(0, 0, 0, 0);
        draw(apart, flat, .5f, 1, 0, 0);
        gColorMask(1, 1, 1, 1);
    }
    gDepthFunc(GL_LESS);
    draw(apart, flat, 0, 0, 1, 0);
    return look(SIDE, SIDE, green, 0);
}

/* A clear of the depth in the middle of a frame, which the driver draws as such a mask. */
static int cleared(int apart)
{
    begin();
    gEnable(GL_DEPTH_TEST);
    gDepthFunc(GL_ALWAYS);
    for (int i = 0; i < 4; i++) {
        draw(apart, slow, -.5f, 1, 0, 0);
        gClear(GL_DEPTH_BUFFER_BIT);
        if (apart) gFinish();
    }
    gDepthFunc(GL_LESS);
    draw(apart, flat, 0, 0, 1, 0);
    return look(SIDE, SIDE, green, 0);
}

int main(void)
{
    static const struct { const char *name; int (*run)(int); } tests[] = {{"stencil", stencil}, {"stencil counted", count}, {"depth", depth}, {"depth cleared", cleared}};
    start();
    framebuffer(SIDE, SIDE, GL_DEPTH24_STENCIL8);
    flat = program(WHOLE, "#version 300 es\nprecision highp float;\nuniform vec4 c;\nout vec4 o;\nvoid main() { o = c; }\n");
    slow = program(WHOLE, "#version 300 es\nprecision highp float;\nuniform vec4 c;\nuniform int turns;\nout vec4 o;\nvoid main() {\n"
        "    float v = gl_FragCoord.x;\n    for (int i = 0; i < turns; i++) v = fract(sin(v) * 43.0) + 1.0;\n"
        "    if (v < 0.5) discard;\n    o = c;\n}\n");
    for (int round = 0; round < 10; round++)
        for (unsigned i = 0; i < sizeof tests / sizeof *tests; i++) {
            char name[99];
            snprintf(name, sizeof name, "%d %s", round, tests[i].name);
            int without = tests[i].run(1);
            verdict(name, tests[i].run(0), without);
        }
    return finish();
}
