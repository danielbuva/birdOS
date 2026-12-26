/* SPDX-License-Identifier: GPL-2.0-or-later
 * One texture, filled anew and drawn again and again within one frame, as a streaming texture is. After eight whole
 * fills Mesa's Panfrost moves it to a plain layout in other memory, but doesn't tell the draws (not repaired upstream):
 * the draw after that fill still shows the picture before. The control finishes each draw before the next fill.
 *    cc -O2 -std=gnu11 mesa-stream-texture-pixels.c -ldl -o mesa-stream-texture-pixels
 *    LIBGL_DRIVERS_PATH=DRIVER ./mesa-stream-texture-pixels       leaves with 1 if a picture is wrong */
#include "mesa-pixels.h"

enum { SIDE = 128, STRIPS = 16 };

static unsigned color(int i) { return 0xff0000u >> (i % 3 * 8) | (unsigned)(i * 5) << 8; }
static unsigned strips(int x, int y) { return (void)x, color(y / (SIDE / STRIPS)); }

static int picture(int apart, GLint strip, int side)
{
    static GLubyte fill[256 * 256][4];
    GLuint t = texture(side, side, 1);
    gClear(GL_COLOR_BUFFER_BIT);
    for (int i = 0; i < STRIPS; i++) {
        unsigned c = color(i);
        for (int n = 0; n < side * side; n++)
            memcpy(fill[n], (GLubyte[]){c >> 16, c >> 8, c, 255}, 4);
        gTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, side, side, GL_RGBA, GL_UNSIGNED_BYTE, fill);
        gUniform1f(strip, i);
        gDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        if (apart) gFinish();
    }
    int bad = look(SIDE, SIDE, strips, 0);
    gDeleteTextures(1, &t);
    return bad;
}

int main(void)
{
    start();
    framebuffer(SIDE, SIDE, 0);
    GLuint p = program("#version 300 es\nuniform float strip;\nout vec2 at;\nvoid main() {\n"
        "    at = vec2(gl_VertexID & 1, gl_VertexID >> 1);\n"
        "    gl_Position = vec4(at.x * 2.0 - 1.0, (strip + at.y) / 8.0 - 1.0, 0.0, 1.0);\n}\n",
        "#version 300 es\nprecision highp float;\nuniform sampler2D t;\nin vec2 at;\nout vec4 o;\nvoid main() { o = texture(t, at); }\n");
    gUseProgram(p);
    gClearColor(0, 0, 0, 1);
    for (int round = 0; round < 3; round++)
        for (int side = 64; side <= 256; side *= 2) {
            char name[99];
            snprintf(name, sizeof name, "%d texture of %d", round, side);
            int without = picture(1, gGetUniformLocation(p, "strip"), side);
            verdict(name, picture(0, gGetUniformLocation(p, "strip"), side), without);
        }
    return finish();
}
