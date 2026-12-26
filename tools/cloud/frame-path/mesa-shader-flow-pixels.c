/* SPDX-License-Identifier: GPL-2.0-or-later
 * Two fragment programs that Mesa 24.0.9 translates wrongly for a Mali-G31. "loop": a value that is used clamped and
 * also carried into the next turn (upstream 18a14c45224). "branch": a texture decides whether another is read, whose
 * level of detail needs the neighbour pixels, also those outside the triangle (upstream 33fef27356a). Each control
 * says the same without the loop or the branch.
 *    cc -O2 -std=gnu11 mesa-shader-flow-pixels.c -ldl -o mesa-shader-flow-pixels
 *    LIBGL_DRIVERS_PATH=DRIVER ./mesa-shader-flow-pixels       leaves with 1 if a picture is wrong */
#include "mesa-pixels.h"

enum { SIDE = 128 };

/* v goes -0.5, 0, 0.5, 1, 1.5, 2: clamped that is 0 + 0 + 0.5 + 1 + 1 + 1 = 3.5, over 8. Carried on clamped it is 4.5. */
static unsigned sum(int x, int y) { return (void)x, (void)y, 0x703300; }
static unsigned level(int x, int y) { return (void)x, (void)y, 0x00ff00; }

static int loop(int turns)
{
    static GLuint p[2];
    static const char *const text[2] = {
        "#version 300 es\nprecision highp float;\nout vec4 o;\nuniform float step;\nuniform int turns;\nvoid main() {\n"
        "    vec3 a = clamp(vec3(1.0, 2.0, 3.0) * step - 1.0, 0.0, 1.0), b = clamp(vec3(4.0, 5.0, 6.0) * step - 1.0, 0.0, 1.0);\n"
        "    float s = a.x + a.y + a.z + b.x + b.y + b.z;\n"
        "    o = vec4(s / 8.0, 0.2, 0.0, 1.0);\n}\n",
        "#version 300 es\nprecision highp float;\nout vec4 o;\nuniform float step;\nuniform int turns;\nvoid main() {\n"
        "    float v = -1.0, s = 0.0;\n    for (int i = 0; i < turns; i++) {\n        v = v + step;\n"
        "        s += clamp(v, 0.0, 1.0);\n    }\n    o = vec4(s / 8.0, 0.2, 0.0, 1.0);\n}\n"};
    if (!p[turns != 0]) p[turns != 0] = program(WHOLE, text[turns != 0]);
    GLuint now = p[turns != 0];
    gUseProgram(now);
    gUniform1f(gGetUniformLocation(now, "step"), .5f);
    gUniform1i(gGetUniformLocation(now, "turns"), turns);
    gClear(GL_COLOR_BUFFER_BIT);
    gDrawArrays(GL_TRIANGLES, 0, 3);
    return look(SIDE, SIDE, sum, 1);
}

/* Many thin triangles, so that most pixels have neighbours outside theirs. Four texels a pixel is level 2, green. */
static int branch(int yes)
{
    static GLuint p[2], mips, mask;
    static GLubyte fill[512 * 512][4];
    if (!mips) {
        mask = texture(4, 4, 1);
        memset(fill, 255, sizeof fill);
        gTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 4, 4, GL_RGBA, GL_UNSIGNED_BYTE, fill);
        mips = texture(512, 512, 10);
        for (int l = 0; l < 10; l++) {
            for (int i = 0; i < (512 >> l) * (512 >> l); i++)
                memcpy(fill[i], (GLubyte[]){l == 2 ? 0 : 255, l == 2 ? 255 : l * 20, 0, 255}, 4);
            gTexSubImage2D(GL_TEXTURE_2D, l, 0, 0, 512 >> l, 512 >> l, GL_RGBA, GL_UNSIGNED_BYTE, fill);
        }
        static const char *const vertex = "#version 300 es\nout vec2 at;\nvoid main() {\n"
            "    int v = gl_VertexID % 6, n = gl_VertexID / 6;\n    int k = v < 3 ? v : 6 - v;\n"
            "    vec2 q = vec2(float(n) + float(k & 1), float(k >> 1) * 43.0) / 43.0;\n"
            "    if (v == 3) q = vec2(float(n + 1), 43.0) / 43.0;\n"
            "    at = q;\n    gl_Position = vec4(q * 2.0 - 1.0, 0.0, 1.0);\n}\n";
        p[0] = program(vertex, "#version 300 es\nprecision highp float;\nin vec2 at;\nout vec4 o;\n"
            "uniform sampler2D mips, mask;\nvoid main() { o = texture(mips, at) * texture(mask, at); }\n");
        p[1] = program(vertex, "#version 300 es\nprecision highp float;\nin vec2 at;\nout vec4 o;\n"
            "uniform sampler2D mips, mask;\nvoid main() {\n    o = vec4(0.0, 0.0, 1.0, 1.0);\n"
            "    if (textureLod(mask, at, 0.0).r > 0.5) o = texture(mips, at);\n}\n");
    }
    gUseProgram(p[yes]);
    gUniform1i(gGetUniformLocation(p[yes], "mask"), 1);
    gActiveTexture(GL_TEXTURE1);
    gBindTexture(GL_TEXTURE_2D, mask);
    gActiveTexture(GL_TEXTURE0);
    gBindTexture(GL_TEXTURE_2D, mips);
    gClear(GL_COLOR_BUFFER_BIT);
    gDrawArrays(GL_TRIANGLES, 0, 6 * 43);
    return look(SIDE, SIDE, level, 0);
}

int main(void)
{
    start();
    framebuffer(SIDE, SIDE, 0);
    gClearColor(0, 0, 1, 1);
    for (int round = 0; round < 3; round++) {
        int without = loop(0);
        verdict("loop", loop(6), without);
        without = branch(0);
        verdict("branch", branch(1), without);
    }
    return finish();
}
