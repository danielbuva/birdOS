/* SPDX-License-Identifier: GPL-2.0-or-later
 * The handheld a look sees when it runs in a web page (README.md): a screen, a
 * pad and a clock here, files in look.mjs. Included after build.py's copy of
 * bird-launcher.c, whose u64 and long have 64 bits there too. Answers follow
 * tools/look/film.c, so that both draw the same pictures. */
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
static int web_must_wait(void *polls, unsigned int count, const void *timeout);
#define BIRD_NO_HOME_NOTE 1
#include "bird-launcher.c"

#define HOST(name) __attribute__((import_module("env"), import_name(#name))) extern
#define EXPORT(name) __attribute__((export_name(#name)))
HOST(open) int host_open(int dir, const char *path, int flags);
HOST(close) void host_close(int fd);
HOST(read) int host_read(int fd, void *to, u32 length, double at);
HOST(write) int host_write(int fd, const void *from, u32 length, double at);
HOST(seek) int host_seek(int fd, double offset, int whence);
HOST(size) int host_size(int fd);
HOST(unlink) int host_unlink(int dir, const char *path);
HOST(rename) int host_rename(int dir, const char *path, int to_dir, const char *to);
HOST(link) int host_link(int dir, const char *path, char *to, u32 length);
HOST(now) double host_now(void);   /* ms since the start */
HOST(date) double host_date(void); /* ms since 1970 */

#define PAD_FD 900
#define FB_FD 901
#define PAD_EVENTS 64U
static _Alignas(16) u8 web_screen[RG34XX_FB_BYTES];
static _Alignas(16) u32 web_rgba[RG34XX_FB_BYTES / 4];
static struct input_event web_pad[PAD_EVENTS];
static u32 web_pad_in, web_pad_out;
static u8 web_held[96];
static double web_timeout; /* ms, or -1 for no end */

/* clang asks for these; the loops must not become calls to themselves. */
void *memset(void *to, int value, __SIZE_TYPE__ length) { u8 *t = to; while (length--) { *t++ = (u8)value; __asm__ volatile(""); } return to; }
void *memcpy(void *to, const void *from, __SIZE_TYPE__ length) { u8 *t = to; const u8 *f = from; while (length--) { *t++ = *f++; __asm__ volatile(""); } return to; }
void *memmove(void *to, const void *from, __SIZE_TYPE__ length) {
    u8 *t = to; const u8 *f = from;
    if (t <= f) return memcpy(to, from, length);
    while (length--) { t[length] = f[length]; __asm__ volatile(""); }
    return to;
}
int memcmp(const void *a, const void *b, __SIZE_TYPE__ length) {
    const u8 *x = a, *y = b;
    for (; length; length--, x++, y++) if (*x != *y) return *x - *y;
    return 0;
}

/* 128-bit product, by hand: there is no compiler library here. */
__int128 __multi3(__int128 a, __int128 b) {
    union { __int128 all; struct { u64 low, high; } half; } x = {a}, y = {b}, out;
    u64 al = x.half.low & 0xffffffffU, ah = x.half.low >> 32, bl = y.half.low & 0xffffffffU, bh = y.half.low >> 32;
    u64 ll = al * bl, middle = ah * bl + (ll >> 32), more = al * bh + (middle & 0xffffffffU);
    out.half.low = more << 32 | (ll & 0xffffffffU);
    out.half.high = ah * bh + (middle >> 32) + (more >> 32) + x.half.low * y.half.high + x.half.high * y.half.low;
    return out.all;
}

/* ---- memory for mapped files: whole pages, given out again after munmap ---- */
extern u8 __heap_base;
static struct { u32 at, pages; int used; } web_block[256];
static u32 web_blocks;
static u32 web_map(u32 length) {
    u32 pages = (length + 65535U) >> 16;
    if (!pages) return 0U;
    for (u32 i = 0; i < web_blocks; i++)
        if (!web_block[i].used && web_block[i].pages >= pages) {
            web_block[i].used = 1;
            return web_block[i].at;
        }
    __SIZE_TYPE__ was = __builtin_wasm_memory_grow(0, pages);
    if (was == (__SIZE_TYPE__)-1 || web_blocks == 256U) return 0U;
    web_block[web_blocks].at = (u32)was << 16, web_block[web_blocks].pages = pages, web_block[web_blocks].used = 1;
    return web_block[web_blocks++].at;
}

static int web_ready(struct pollfd *polls, u32 count) {
    int ready = 0;
    for (u32 i = 0; i < count; i++) {
        polls[i].revents = polls[i].fd == PAD_FD && web_pad_out != web_pad_in ? POLLIN : 0;
        ready += polls[i].revents != 0;
    }
    return ready;
}

static int web_must_wait(void *polls, unsigned int count, const void *until) {
    const struct timespec *timeout = until;
    if (web_ready(polls, count) || (timeout && !timeout->sec && !timeout->nsec)) return 0;
    web_timeout = timeout ? (double)timeout->sec * 1000. + (double)(timeout->nsec / 1000000) : -1.;
    return 1;
}

#define P(a) ((void *)(u32)(a))
long bird_test_syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    (void)a5;
    switch (number) {
    case 56:
        if (string_equal(P(a1), BIRD_DEVICE_INPUT_NODE)) return PAD_FD;
        if (string_equal(P(a1), "/dev/fb0")) return FB_FD;
        return host_open((int)a0, P(a1), (int)a2);
    case 57: if (a0 != PAD_FD && a0 != FB_FD) host_close((int)a0); return 0;
    case 62: return host_seek((int)a0, (double)a1, (int)a2);
    case 63:
        if (a0 != PAD_FD) return host_read((int)a0, P(a1), (u32)a2, -1.);
        if (web_pad_out == web_pad_in) return -EAGAIN;
        *(struct input_event *)P(a1) = web_pad[web_pad_out++ % PAD_EVENTS];
        return sizeof(struct input_event);
    case 64: return host_write((int)a0, P(a1), (u32)a2, -1.);
    case 67: return host_read((int)a0, P(a1), (u32)a2, (double)a3);
    case 68: return host_write((int)a0, P(a1), (u32)a2, (double)a3);
    case 44: { /* fstatfs: a made-up 64 GB card, 38.2 GB of it free */
        u64 *v = P(a1);
        v[1] = 32768, v[2] = 1953125, v[3] = v[4] = 1165771;
        return 0;
    }
    case 35: return host_unlink((int)a0, P(a1));
    case 38: case 276: return host_rename((int)a0, P(a1), (int)a2, P(a3));
    case 78: return host_link((int)a0, P(a1), P(a2), (u32)a3);
    case 29:
        if (a0 == FB_FD && a1 == FBIOGET_VSCREENINFO) {
            struct fb_var_screeninfo *v = P(a2);
            *v = (struct fb_var_screeninfo){.xres = RG34XX_FB_WIDTH, .xres_virtual = RG34XX_FB_WIDTH,
                .yres = RG34XX_FB_HEIGHT, .yres_virtual = RG34XX_FB_HEIGHT, .bits_per_pixel = 32,
                .red = {16, 8, 0}, .green = {8, 8, 0}, .blue = {0, 8, 0}};
        } else if (a0 == FB_FD && a1 == FBIOGET_FSCREENINFO) {
            struct fb_fix_screeninfo *f = P(a2);
            for (u32 i = 0; i < sizeof(*f); i++) ((u8 *)f)[i] = 0;
            f->type = FB_TYPE_PACKED_PIXELS, f->visual = FB_VISUAL_TRUECOLOR;
            f->xpanstep = f->ypanstep = 1;
            f->line_length = RG34XX_FB_STRIDE, f->smem_len = RG34XX_FB_BYTES;
        } else if (a0 == PAD_FD && (a1 & 0xffff) == 0x4518) {
            for (u32 i = 0; i < 96; i++) ((u8 *)P(a2))[i] = web_held[i];
        }
        return 0;
    case 73: return web_ready(P(a0), (u32)a1);
    case 82: case 101: case 233: return 0;
    case 113: {
        struct timespec *t = P(a1);
        u64 ms = (u64)(a0 == 0 ? host_date() : host_now());
        t->sec = (s64)(ms / 1000U), t->nsec = (s64)(ms % 1000U * 1000000U);
        return 0;
    }
    case 215:
        for (u32 i = 0; i < web_blocks; i++) if (web_block[i].at == (u32)a0) web_block[i].used = 0;
        return 0;
    case 222: {
        if (a4 == FB_FD) return (long)(u32)web_screen;
        int size = host_size((int)a4);
        u32 at = size < 0 ? 0U : web_map((u32)a1);
        if (!at) return -12;
        int got = host_read((int)a4, P(at), (u32)a1, 0.);
        for (u32 i = got < 0 ? 0U : (u32)got; i < (u32)a1; i++) ((u8 *)P(at))[i] = 0;
        return at;
    }
    case 93: __builtin_trap();
    default: return -38;
    }
}

/* ---- what look.mjs calls ---- */

/* One turn: until the menu waits (-1, then web_wait) or leaves with an action. */
EXPORT(run) int web_run(void) { return application(); }
EXPORT(wait) double web_wait(void) { return web_timeout; }
EXPORT(name) const char *web_name(void) { return LOOK_NAME; }
EXPORT(button) int web_button(u32 code, int down) {
    if (code >= 96U * 8U || web_pad_in - web_pad_out == PAD_EVENTS) return 0;
    if (!!(web_held[code / 8U] >> (code % 8U) & 1U) == !!down) return 0;
    web_held[code / 8U] ^= (u8)(1U << (code % 8U));
    struct input_event *e = &web_pad[web_pad_in++ % PAD_EVENTS];
    *e = (struct input_event){0};
    e->type = EV_KEY, e->code = (u16)code, e->value = !!down;
    return 1;
}
EXPORT(screen) const u8 *web_bgrx(void) { return web_screen; }
/* The rows that changed since the last call as canvas pixels: first << 16 | end, 0 for none. */
EXPORT(pixels) const u32 *web_pixels(void) { return web_rgba; }
EXPORT(paint) u32 web_paint(void) {
    const u32 *from = (const u32 *)web_screen;
    u32 first = RG34XX_FB_HEIGHT, end = 0U;
    for (u32 y = 0; y < RG34XX_FB_HEIGHT; y++) {
        u32 *to = web_rgba + y * RG34XX_FB_WIDTH, differs = 0U;
        for (u32 x = 0; x < RG34XX_FB_WIDTH; x++) {
            u32 p = *from++, c = 0xff000000U | (p & 0xffU) << 16 | (p & 0xff00U) | (p >> 16 & 0xffU);
            differs |= to[x] ^ c;
            to[x] = c;
        }
        if (differs) {
            if (first > y) first = y;
            end = y + 1U;
        }
    }
    return end ? first << 16 | end : 0U;
}
