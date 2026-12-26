// SPDX-License-Identifier: GPL-2.0-or-later
/* What a new shader costs in the OpenGL ES driver, with the shaders that games really hand it.
 *   mesa-shader-cost ROUNDS FILE...    FILE as Mesa writes it with MESA_SHADER_CAPTURE_PATH: "[vertex shader]" and "[fragment shader]", each followed by its text
 * Each program is compiled, linked and drawn with once, on its own thread's clock. Set MESA_SHADER_CACHE_DISABLE=true, or later rounds find it kept.
 * Prints ms of processor time: compile, link, first draw. With EACH=1 one line a program, with MAPS=FILE the memory map, for counting tools. No window. Links nothing but the C library. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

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

static double used(void) { struct timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void die(const char *what) { fprintf(stderr, "%s\n", what); exit(2); }

static char *section(char *text, const char *name)   /* cuts the text into its sections */
{
    char *at = strstr(text, name), *end;
    if (!at || !(at = strchr(at, '\n'))) return NULL;
    end = strstr(++at, "\n[");
    while (end && strncmp(end + 2, "vertex shader]", 14) && strncmp(end + 2, "fragment shader]", 16)) end = strstr(end + 1, "\n[");
    return end ? strndup(at, end - at) : strdup(at);
}

int main(int argc, char **argv)
{
    if (argc < 3) die("mesa-shader-cost ROUNDS FILE...");
    int rounds = atoi(argv[1]), files = argc - 2, good = 0, each = getenv("EACH") != NULL;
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

    char **vs = calloc(files, sizeof *vs), **fs = calloc(files, sizeof *fs);
    for (int i = 0; i < files; i++) {
        FILE *f = fopen(argv[i + 2], "rb");
        if (!f) die(argv[i + 2]);
        fseek(f, 0, SEEK_END);
        long size = ftell(f);
        rewind(f);
        char *text = calloc(size + 1, 1);
        if (fread(text, 1, size, f) != (size_t)size) die("read");
        fclose(f);
        vs[i] = section(text, "[vertex shader]");
        fs[i] = section(text, "[fragment shader]");
        free(text);
    }
    for (int r = 0; r < rounds; r++) {
        double sum[3] = {0}, worst = 0;
        int worst_at = 0, texts = 0;
        good = 0;
        for (int i = 0; i < files; i++) {
            if (!vs[i] || !fs[i]) continue;
            double t[4] = {used()};
            GLuint p = gCreateProgram(), s[2];
            GLint ok = 1;
            for (int k = 0; k < 2; k++) {
                const char *text = k ? fs[i] : vs[i];
                gShaderSource(s[k] = gCreateShader(k ? GL_FRAGMENT_SHADER : GL_VERTEX_SHADER), 1, &text, 0);
                gCompileShader(s[k]);
                gGetShaderiv(s[k], GL_COMPILE_STATUS, &ok);
                if (!ok) { char log[512]; gGetShaderInfoLog(s[k], sizeof log, 0, log); if (!r) fprintf(stderr, "%s: %s\n", argv[i + 2], log); break; }
                gAttachShader(p, s[k]);
                texts += strlen(text);
            }
            if (!ok) continue;
            t[1] = used();
            gLinkProgram(p);
            gGetProgramiv(p, GL_LINK_STATUS, &ok);
            if (!ok) { char log[512]; gGetProgramInfoLog(p, sizeof log, 0, log); if (!r) fprintf(stderr, "%s: %s\n", argv[i + 2], log); continue; }
            t[2] = used();
            gUseProgram(p);
            gDrawArrays(GL_TRIANGLES, 0, 3);
            gFinish();
            t[3] = used();
            for (int k = 0; k < 3; k++) sum[k] += t[k + 1] - t[k];
            if (t[3] - t[0] > worst) worst = t[3] - t[0], worst_at = i;
            if (each) printf("  %8.3f %8.3f %8.3f %s\n", t[1] - t[0], t[2] - t[1], t[3] - t[2], argv[i + 2]);
            gUseProgram(0);
            for (int k = 0; k < 2; k++) gDeleteShader(s[k]);
            gDeleteProgram(p);
            good++;
        }
        printf("round %d: %d programs, %d bytes, compile %.1f link %.1f draw %.1f all %.1f ms, worst %.1f %s\n", r, good, texts, sum[0], sum[1], sum[2], sum[0] + sum[1] + sum[2], worst, argv[worst_at + 2]);
    }
    if (getenv("MAPS")) {
        FILE *in = fopen("/proc/self/maps", "r"), *out = fopen(getenv("MAPS"), "w");
        for (int c; in && out && (c = getc(in)) != EOF;) putc(c, out);
        if (out) fclose(out);
    }
    fflush(stdout);
    _Exit(0);
}
