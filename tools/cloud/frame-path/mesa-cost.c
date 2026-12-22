/* What one Mesa costs a program's CPU, before the first picture and then for
 * draws, fresh indices and read-backs. Prints its CPU time for each step; under
 * "qemu -icount shift=0" a nanosecond is one instruction, kernel included. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <fcntl.h>
#include <gbm.h>
#include <stdio.h>
#include <time.h>

static long long last;
static void step(const char *what)
{
    struct timespec now;
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &now);
    long long ns = now.tv_sec * 1000000000LL + now.tv_nsec;
    if (what)
        printf("mesa-cost %-22s %10.3f million\n", what, (ns - last) / 1e6);
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &now);
    last = now.tv_sec * 1000000000LL + now.tv_nsec;
}

enum { ROUNDS = 100, DRAWS = 100, INDICES = 30000, WIDTH = 320, HEIGHT = 240 };
static GLushort indices[INDICES];
static unsigned pixels[WIDTH * HEIGHT];

static GLuint shader(GLenum type, const char *source)
{
    GLint ok;
    GLuint id = glCreateShader(type);
    glShaderSource(id, 1, &source, NULL);
    glCompileShader(id);
    glGetShaderiv(id, GL_COMPILE_STATUS, &ok);
    if (!ok)
        puts("mesa-cost: shader failed");
    return id;
}

int main(void)
{
    EGLint count;
    EGLConfig config;
    static const EGLint want[] = { EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_NONE };
    static const EGLint two[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
    struct gbm_device *gbm = gbm_create_device(open("/dev/dri/renderD128", O_RDWR | O_CLOEXEC));

    step(NULL);
    EGLDisplay display = eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, gbm, NULL);
    if (!eglInitialize(display, NULL, NULL))
        return puts("mesa-cost: no EGL"), 1;
    step("eglInitialize");
    eglChooseConfig(display, want, &config, 1, &count);
    EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, two);
    if (!eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, context))
        return puts("mesa-cost: no context"), 1;
    step("context");
    GLuint vertex = shader(GL_VERTEX_SHADER,
        "attribute vec4 p; varying vec2 t; void main() { t = p.zw; gl_Position = vec4(p.xy, 0, 1); }");
    step("first shader");
    GLuint fragment = shader(GL_FRAGMENT_SHADER,
        "precision mediump float; varying vec2 t; uniform vec4 c; void main() { gl_FragColor = c + vec4(t, 0, 0); }");
    step("second shader");
    GLuint program = glCreateProgram();
    glAttachShader(program, vertex);
    glAttachShader(program, fragment);
    glBindAttribLocation(program, 0, "p");
    glLinkProgram(program);
    step("link");

    GLuint texture, target, buffer[2];
    glGenTextures(1, &texture);
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, WIDTH, HEIGHT, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    glGenFramebuffers(1, &target);
    glBindFramebuffer(GL_FRAMEBUFFER, target);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0);
    glViewport(0, 0, WIDTH, HEIGHT);
    glUseProgram(program);
    GLint color = glGetUniformLocation(program, "c");
    static GLfloat corners[1024][4];
    glGenBuffers(2, buffer);
    glBindBuffer(GL_ARRAY_BUFFER, buffer[0]);
    glBufferData(GL_ARRAY_BUFFER, sizeof(corners), corners, GL_STATIC_DRAW);
    glVertexAttribPointer(0, 4, GL_FLOAT, GL_FALSE, 0, NULL);
    glEnableVertexAttribArray(0);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, buffer[1]);
    for (int i = 0; i < INDICES; i++)
        indices[i] = i * 7 % 1024;
    glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof(indices), indices, GL_DYNAMIC_DRAW);
    glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, NULL);
    glFinish();
    step("first draw");
    for (int i = 0; i < ROUNDS; i++) {
        for (int j = 0; j < DRAWS; j++) {
            glUniform4f(color, i, j, 0, 1);
            glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, NULL);
        }
        glFlush();
    }
    glFinish();
    step("10000 small draws");
    for (int i = 0; i < ROUNDS; i++) {
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof(indices), indices, GL_DYNAMIC_DRAW);
        glFlush();
    }
    glFinish();
    step("3M indices sent");
    for (int i = 0; i < ROUNDS; i++) {
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof(indices), indices, GL_DYNAMIC_DRAW);
        glDrawElements(GL_TRIANGLES, INDICES, GL_UNSIGNED_SHORT, NULL);
        glFlush();
    }
    glFinish();
    step("3M indices sent, drawn");
    for (int i = 0; i < ROUNDS; i++) {
        glClearColor(i & 1, 0, 0, 1);
        glClear(GL_COLOR_BUFFER_BIT);
        glReadPixels(0, 0, WIDTH, HEIGHT, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
    }
    step("100 read-backs");
    printf("mesa-cost: %s, %s\n", glGetString(GL_VERSION), glGetString(GL_RENDERER));
    return 0;
}
