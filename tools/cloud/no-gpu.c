/* RetroArch on Panfrost without a GPU, to count what a start costs (docs/SD_CARD.md).
 *
 * Mesa's own stand-in for the kernel, libpanfrost_noop_drm_shim.so (-Dtools=drm-shim), takes
 * all work and draws nothing. A Wayland compositor can't show such pictures, so this gives
 * each window a surface that nobody shows.
 *
 *   gcc -shared -fPIC -O1 no-gpu.c -o no-gpu.so -ldl
 *   PAN_GPU_ID=7093 LD_PRELOAD="libpanfrost_noop_drm_shim.so ./no-gpu.so" retroarch ... */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#define R(n) ((__typeof__(&n))dlsym(RTLD_NEXT, #n))
static EGLDisplay disp(void) { return R(eglGetPlatformDisplay)(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, 0); }
EGLDisplay eglGetPlatformDisplay(EGLenum p, void *d, const EGLAttrib *a) { return disp(); }
EGLDisplay eglGetPlatformDisplayEXT(EGLenum p, void *d, const EGLint *a) { return disp(); }
EGLDisplay eglGetDisplay(EGLNativeDisplayType d) { return disp(); }
EGLBoolean eglChooseConfig(EGLDisplay d, const EGLint *a, EGLConfig *c, EGLint n, EGLint *m) {
    EGLint b[64]; int i = 0;
    if (a) for (; a[i] != EGL_NONE && i < 60; i += 2) { b[i] = a[i]; b[i + 1] = a[i] == EGL_SURFACE_TYPE ? EGL_PBUFFER_BIT : a[i + 1]; }
    b[i] = EGL_NONE; return R(eglChooseConfig)(d, b, c, n, m);
}
static EGLSurface surf(EGLDisplay d, EGLConfig c) {
    const EGLint a[] = {EGL_WIDTH, 720, EGL_HEIGHT, 480, EGL_NONE};
    return R(eglCreatePbufferSurface)(d, c, a);
}
EGLSurface eglCreateWindowSurface(EGLDisplay d, EGLConfig c, EGLNativeWindowType w, const EGLint *a) { return surf(d, c); }
EGLSurface eglCreatePlatformWindowSurfaceEXT(EGLDisplay d, EGLConfig c, void *w, const EGLint *a) { return surf(d, c); }
EGLSurface eglCreatePlatformWindowSurface(EGLDisplay d, EGLConfig c, void *w, const EGLAttrib *a) { return surf(d, c); }
__eglMustCastToProperFunctionPointerType eglGetProcAddress(const char *n) {
    if (!strcmp(n, "eglGetPlatformDisplayEXT")) return (void *)eglGetPlatformDisplayEXT;
    if (!strcmp(n, "eglGetPlatformDisplay")) return (void *)eglGetPlatformDisplay;
    if (!strcmp(n, "eglCreatePlatformWindowSurfaceEXT")) return (void *)eglCreatePlatformWindowSurfaceEXT;
    return R(eglGetProcAddress)(n);
}
