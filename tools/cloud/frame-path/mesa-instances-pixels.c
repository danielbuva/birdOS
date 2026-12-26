/* SPDX-License-Identifier: GPL-2.0-or-later
 * Two draws from the same vertex buffers, nothing changed between them but how many vertices, how many instances or
 * where they start. Mesa 24.0.9 keeps the first draw's description of the buffers for the second (upstream
 * 7a30a999e0a). The control finishes the first draw before the second, which makes the driver describe them anew.
 *    cc -O2 -std=gnu11 mesa-instances-pixels.c -ldl -o mesa-instances-pixels
 *    LIBGL_DRIVERS_PATH=DRIVER ./mesa-instances-pixels       leaves with 1 if a picture is wrong */
#include "mesa-pixels.h"

enum { SIDE = 128, CELL = 16, CELLS = 64 };

static unsigned color(int i) { return (unsigned)(i * 37 % 256) << 16 | (unsigned)(255 - i * 3) << 8 | (unsigned)(i * 91 % 256); }
static unsigned cells(int x, int y) { return color(y / CELL * 8 + x / CELL); }
/* Only the first cell */
static unsigned one(int x, int y) { return x < CELL && y < CELL ? color(0) : 0; }

/* What is drawn: first vertex, vertices, instances. Vertices 0 to 5, 6 to 11 and 12 to 23 each make a whole cell. */
struct part { int first, count, instances; };

static int picture(int apart, int elements, struct part a, struct part b)
{
    gClear(GL_COLOR_BUFFER_BIT);
    gFinish();
    for (int i = 0; i < 2; i++) {
        struct part p = i ? b : a;
        if (elements)
            gDrawElementsInstanced(GL_TRIANGLES, p.count, GL_UNSIGNED_SHORT, (void *)(p.first * sizeof(GLushort)), p.instances);
        else
            gDrawArraysInstanced(GL_TRIANGLES, p.first, p.count, p.instances);
        if (apart) gFinish();
    }
    return look(SIDE, SIDE, b.instances == 1 && a.instances == 1 ? one : cells, 1);
}

int main(void)
{
    static const GLfloat quad[6][2] = {{0, 0}, {1, 0}, {0, 1}, {0, 1}, {1, 0}, {1, 1}};
    static const struct { const char *name; struct part a, b; } tests[] = {
        {"one, then many", {0, 6, 1}, {0, 6, CELLS}},
        {"many, then one", {0, 6, CELLS}, {0, 6, 1}},
        {"few vertices, then more", {0, 6, 3}, {12, 12, CELLS}},
        {"more vertices, then few", {12, 12, 3}, {0, 6, CELLS}},
        {"another first vertex", {0, 6, 3}, {6, 6, CELLS}},
        {"one and one", {0, 6, 1}, {6, 6, 1}},
    };
    GLfloat vertices[24][2], instances[CELLS][5];
    GLushort indices[24];
    GLuint array, buffers[3];
    start();
    framebuffer(SIDE, SIDE, 0);
    gUseProgram(program("#version 300 es\nlayout(location=0) in vec2 corner;\nlayout(location=1) in vec2 cell;\n"
        "layout(location=2) in vec3 color;\nout vec3 c;\nvoid main() {\n    c = color;\n"
        "    gl_Position = vec4((cell + corner) / 4.0 - 1.0, 0.0, 1.0);\n}\n",
        "#version 300 es\nprecision highp float;\nin vec3 c;\nout vec4 o;\nvoid main() { o = vec4(c, 1.0); }\n"));
    for (int i = 0; i < 24; i++) {
        memcpy(vertices[i], quad[i % 6], sizeof quad[0]);
        indices[i] = i;
    }
    for (int i = 0; i < CELLS; i++) {
        unsigned c = color(i);
        memcpy(instances[i], (GLfloat[]){i % 8, i / 8, (c >> 16) / 255.f, (c >> 8 & 255) / 255.f, (c & 255) / 255.f}, sizeof instances[0]);
    }
    gGenVertexArrays(1, &array);
    gBindVertexArray(array);
    gGenBuffers(3, buffers);
    gBindBuffer(GL_ARRAY_BUFFER, buffers[0]);
    gBufferData(GL_ARRAY_BUFFER, sizeof vertices, vertices, GL_STATIC_DRAW);
    gVertexAttribPointer(0, 2, GL_FLOAT, 0, 0, NULL);
    gBindBuffer(GL_ARRAY_BUFFER, buffers[1]);
    gBufferData(GL_ARRAY_BUFFER, sizeof instances, instances, GL_STATIC_DRAW);
    gVertexAttribPointer(1, 2, GL_FLOAT, 0, sizeof instances[0], NULL);
    gVertexAttribPointer(2, 3, GL_FLOAT, 0, sizeof instances[0], (void *)8);
    gVertexAttribDivisor(1, 1);
    gVertexAttribDivisor(2, 1);
    for (int i = 0; i < 3; i++) gEnableVertexAttribArray(i);
    gBindBuffer(GL_ELEMENT_ARRAY_BUFFER, buffers[2]);
    gBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof indices, indices, GL_STATIC_DRAW);
    gClearColor(0, 0, 0, 1);
    for (int round = 0; round < 3; round++)
        for (unsigned i = 0; i < 2 * sizeof tests / sizeof *tests; i++) {
            char name[99];
            snprintf(name, sizeof name, "%d %s%s", round, tests[i / 2].name, i & 1 ? ", by index" : "");
            int without = picture(1, i & 1, tests[i / 2].a, tests[i / 2].b);
            verdict(name, picture(0, i & 1, tests[i / 2].a, tests[i / 2].b), without);
        }
    return finish();
}
