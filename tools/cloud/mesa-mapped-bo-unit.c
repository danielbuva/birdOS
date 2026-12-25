/* On a handheld: does every picture stay right while the kernel takes back the
 * graphics buffers that wait to be used again? (docs/MESA_MAPPED_BO_REVIEW.md)
 *
 *   mesa-mapped-bo-unit SECONDS [purge] [wrong]
 *
 * Every round makes textures, vertex buffers and a target of new sizes, fills them,
 * draws, reads the picture back, compares every pixel and deletes them all. The
 * driver keeps them for a second and hands them out again. With `purge` a second
 * thread writes 2 to /proc/sys/vm/drop_caches ten times a second (root), which
 * makes the kernel's graphics driver take the waiting ones back. It says so in
 * dmesg: "Purging N bytes". `wrong` spoils one texel, which must be found.
 *
 * Nothing is linked but the C library, so one source serves both widths:
 *   aarch64-linux-gnu-gcc -O2 -o unit64 mesa-mapped-bo-unit.c
 *   arm-linux-gnueabihf-gcc -O2 -o unit32 mesa-mapped-bo-unit.c */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define EGL_CALLS(X) X(GetPlatformDisplay) X(Initialize) X(BindAPI) X(ChooseConfig) X(CreateContext) X(MakeCurrent) X(GetError)
#define GL_CALLS(X) X(GetString) X(GetError) X(GenTextures) X(BindTexture) X(TexParameteri) X(TexImage2D) X(TexSubImage2D) \
    X(DeleteTextures) X(GenBuffers) X(BindBuffer) X(BufferData) X(DeleteBuffers) X(MapBufferRange) X(UnmapBuffer) \
    X(GenFramebuffers) X(BindFramebuffer) X(FramebufferTexture2D) X(CheckFramebufferStatus) X(DeleteFramebuffers) \
    X(CreateShader) X(ShaderSource) X(CompileShader) X(GetShaderiv) X(CreateProgram) X(AttachShader) X(LinkProgram) \
    X(GetProgramiv) X(UseProgram) X(VertexAttribPointer) X(EnableVertexAttribArray) X(Viewport) X(DrawArrays) \
    X(ReadPixels) X(PixelStorei) X(Finish)
#define DECLARE_EGL(n) static __typeof__(egl##n) *e##n;
#define DECLARE_GL(n) static __typeof__(gl##n) *g##n;
EGL_CALLS(DECLARE_EGL)
GL_CALLS(DECLARE_GL)

enum { SIDE = 512, TEXTURES = 12 };
static volatile int stop;
static long purges;
static uint32_t state = 2463534242u;

static uint32_t any(uint32_t below)
{
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state % below;
}

static uint32_t texel(uint32_t seed, uint32_t x, uint32_t y)
{
    uint32_t v = (x * 73856093u) ^ (y * 19349663u) ^ (seed * 83492791u);
    return v ^ v >> 15;
}

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static void die(const char *what)
{
    fprintf(stderr, "%s\n", what);
    exit(2);
}

static void *purger(void *unused)
{
    (void)unused;
    while (!stop) {
        int fd = open("/proc/sys/vm/drop_caches", O_WRONLY);
        if (fd < 0 || write(fd, "2\n", 2) != 2)
            die("cannot write drop_caches");
        close(fd);
        purges++;
        usleep(100000);
    }
    return NULL;
}

/* Mapped graphics buffers, and the highest address space used. */
static void memory(int *buffers, long *peak)
{
    char line[512];
    FILE *f = fopen("/proc/self/maps", "r");
    for (*buffers = 0; f && fgets(line, sizeof line, f);)
        *buffers += strstr(line, "/dev/dri/") != NULL;
    if (f)
        fclose(f);
    f = fopen("/proc/self/status", "r");
    for (*peak = 0; f && fgets(line, sizeof line, f);)
        if (!strncmp(line, "VmPeak:", 7))
            *peak = atol(line + 7);
    if (f)
        fclose(f);
}

static GLuint shader(GLenum kind, const char *text)
{
    GLuint s = gCreateShader(kind);
    GLint ok = 0;
    gShaderSource(s, 1, &text, NULL);
    gCompileShader(s);
    gGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok)
        die("shader");
    return s;
}

static void context(void)
{
    void *egl = dlopen("libEGL.so.1", RTLD_NOW | RTLD_GLOBAL), *gl = dlopen("libGLESv2.so.2", RTLD_NOW | RTLD_GLOBAL);
    if (!egl || !gl)
        die(dlerror());
#define LOAD_EGL(n) if (!(e##n = (__typeof__(e##n))dlsym(egl, "egl" #n))) die("egl" #n);
#define LOAD_GL(n) if (!(g##n = (__typeof__(g##n))dlsym(gl, "gl" #n))) die("gl" #n);
    EGL_CALLS(LOAD_EGL)
    GL_CALLS(LOAD_GL)
    EGLDisplay d = eGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
    EGLConfig config;
    EGLint n = 0, want[] = { EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_NONE };
    EGLint version[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE };
    if (d == EGL_NO_DISPLAY || !eInitialize(d, NULL, NULL) || !eBindAPI(EGL_OPENGL_ES_API))
        die("no display");
    eChooseConfig(d, want, &config, 1, &n);
    EGLContext c = eCreateContext(d, n ? config : EGL_NO_CONFIG_KHR, EGL_NO_CONTEXT, version);
    if (c == EGL_NO_CONTEXT || !eMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, c))
        die("no context");
}

int main(int argc, char **argv)
{
    double seconds = argc > 1 ? atof(argv[1]) : 10, end, last = 0;
    int purge = 0, wrong = 0, most = 0;
    long rounds = 0, compared = 0, faults = 0, peak = 0;
    static uint32_t fill[256 * 256], picture[SIDE * SIDE];
    for (int i = 2; i < argc; i++) {
        purge |= !strcmp(argv[i], "purge");
        wrong |= !strcmp(argv[i], "wrong");
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    context();
    printf("%d bit, %s, %s\n", (int)sizeof(void *) * 8, gGetString(GL_RENDERER), gGetString(GL_VERSION));
    GLuint p = gCreateProgram();
    gAttachShader(p, shader(GL_VERTEX_SHADER, "#version 300 es\nlayout(location=0) in vec2 at;"
                                              "void main() { gl_Position = vec4(at, 0.0, 1.0); }"));
    /* The texel under this pixel, untouched by filters. */
    gAttachShader(p, shader(GL_FRAGMENT_SHADER, "#version 300 es\nprecision highp float; uniform highp sampler2D t; out vec4 c;"
                                                "void main() { c = texelFetch(t, ivec2(gl_FragCoord.xy) % textureSize(t, 0), 0); }"));
    GLint ok = 0;
    gLinkProgram(p);
    gGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok)
        die("program");
    gUseProgram(p);
    gEnableVertexAttribArray(0);
    gPixelStorei(GL_UNPACK_ALIGNMENT, 4);
    pthread_t thread;
    if (purge && pthread_create(&thread, NULL, purger, NULL))
        die("thread");

    for (end = now() + seconds; now() < end; rounds++) {
        GLuint t[TEXTURES], b[TEXTURES], target, frame;
        int w = 64 + any(SIDE - 63), h = 64 + any(SIDE - 63);
        gGenTextures(1, &target);
        gBindTexture(GL_TEXTURE_2D, target);
        gTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
        gGenFramebuffers(1, &frame);
        gBindFramebuffer(GL_FRAMEBUFFER, frame);
        gFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, target, 0);
        if (gCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
            die("target");
        gViewport(0, 0, w, h);
        gGenTextures(TEXTURES, t);
        gGenBuffers(TEXTURES, b);
        for (int i = 0; i < TEXTURES; i++) {
            uint32_t tw = 1 + any(256), th = 1 + any(256), seed = any(1u << 30), bytes = 32 + 32 * any(8192);
            for (uint32_t y = 0; y < th; y++)
                for (uint32_t x = 0; x < tw; x++)
                    fill[y * tw + x] = texel(seed, x, y);
            if (wrong && rounds == 3 && i == 5)
                fill[0] ^= 1;
            gBindTexture(GL_TEXTURE_2D, t[i]);
            gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
            gTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
            /* Whole at once, or first empty and then filled. */
            gTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, tw, th, 0, GL_RGBA, GL_UNSIGNED_BYTE, i & 1 ? fill : NULL);
            if (!(i & 1))
                gTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, tw, th, GL_RGBA, GL_UNSIGNED_BYTE, fill);
            /* The corners at the end of a buffer whose other bytes nobody reads. */
            static const float corners[8] = { -1, -1, 1, -1, -1, 1, 1, 1 };
            gBindBuffer(GL_ARRAY_BUFFER, b[i]);
            gBufferData(GL_ARRAY_BUFFER, bytes, NULL, i & 2 ? GL_STREAM_DRAW : GL_STATIC_DRAW);
            char *to = gMapBufferRange(GL_ARRAY_BUFFER, 0, bytes, GL_MAP_WRITE_BIT | GL_MAP_INVALIDATE_BUFFER_BIT);
            if (!to)
                die("map");
            memset(to, 0x7f, bytes - sizeof corners);
            memcpy(to + bytes - sizeof corners, corners, sizeof corners);
            gUnmapBuffer(GL_ARRAY_BUFFER);
            gVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, (void *)(uintptr_t)(bytes - sizeof corners));
            gDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
            gReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, picture);
            long bad = 0;
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++)
                    bad += picture[y * w + x] != texel(seed, x % tw, y % th);
            compared += (long)w * h;
            if (bad && faults < 20 * (long)SIDE * SIDE)
                printf("WRONG round %ld texture %d: %ld of %d pixels, %ux%u on %dx%d\n", rounds, i, bad, w * h, tw, th, w, h);
            faults += bad;
        }
        gBindFramebuffer(GL_FRAMEBUFFER, 0);
        gDeleteFramebuffers(1, &frame);
        gDeleteTextures(1, &target);
        gDeleteTextures(TEXTURES, t);
        gDeleteBuffers(TEXTURES, b);
        GLenum error = gGetError();
        if (error) {
            printf("WRONG round %ld: GL error 0x%x\n", rounds, error);
            faults++;
        }
        /* Now and then nothing is in use, so a purge finds all of them waiting. */
        if (rounds % 8 == 7) {
            gFinish();
            usleep(1000 * any(250));
        }
        if (now() - last > 1) {
            int buffers;
            memory(&buffers, &peak);
            most = buffers > most ? buffers : most;
            last = now();
        }
    }
    stop = 1;
    if (purge)
        pthread_join(thread, NULL);
    printf("%s: %ld rounds, %ld pixels compared, %ld wrong, %ld purges asked, up to %d buffers mapped, address space up to %ld MB\n",
           faults ? "FAILED" : "ok", rounds, compared, faults, purges, most, peak / 1024);
    return faults != 0;
}
