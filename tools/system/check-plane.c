// SPDX-License-Identifier: GPL-3.0-or-later
/* A pretend H700 display for bird-plane.h, standing in for libdrm and the
 * kernel. It refuses what the kernel refuses, changes the picture only at a
 * refresh, and draws what the panel would show.
 *
 * test-bird-plane.py builds this file as a program that checks the engine.
 * With -DCHECK_PRELOAD -shared it is a library to run the whole RetroArch on,
 * see docs/PLANE_DISPLAY.md. The scaler's own arithmetic is checked apart,
 * against the registers h700-plane.patch writes. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#include <drm_fourcc.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

enum { SCREEN_W = 720, SCREEN_H = 480, CRTC = 50, PANEL = 60, TV = 61, ENCODER = 70 };
enum { P_FB, P_CRTC, P_SX, P_SY, P_SW, P_SH, P_X, P_Y, P_W, P_H, P_FILTER, P_TYPE, P_ZPOS, PROPS };
static const char *const prop_names[PROPS] = { "FB_ID", "CRTC_ID", "SRC_X", "SRC_Y", "SRC_W",
   "SRC_H", "CRTC_X", "CRTC_Y", "CRTC_W", "CRTC_H", "SCALING_FILTER", "type", "zpos" };

struct state { uint64_t v[3][PROPS]; };
struct buffer { uint32_t fb, width, height, pitch, format, bpp; size_t size; uint8_t *map; bool live; };

static struct display
{
   struct state now, next;           /* on the panel, and from the next refresh on */
   bool waiting, event;
   void *user;
   int64_t due, clock;               /* microseconds */
   bool no_scaler, tv, dark, atomic;
   struct buffer buffer[64];
   uint32_t used;
   uint64_t sum;                     /* of the game's image when it went on */
   /* What a real panel would have shown wrong, and what was asked of it. */
   unsigned torn, lost, refused, busy, commits, reshapes, modesets, flips, tests, live;
} fake = {
   .now.v = {
      /* channel 0, the primary with the launcher's page, and channel 7 */
      { [P_TYPE] = DRM_PLANE_TYPE_OVERLAY, [P_ZPOS] = 0 },
      { [P_FB] = 1, [P_CRTC] = CRTC, [P_SW] = SCREEN_W << 16, [P_SH] = SCREEN_H << 16,
        [P_W] = SCREEN_W, [P_H] = SCREEN_H, [P_TYPE] = DRM_PLANE_TYPE_PRIMARY, [P_ZPOS] = 1 },
      { [P_TYPE] = DRM_PLANE_TYPE_OVERLAY, [P_ZPOS] = 2 },
   },
};

static drmModeModeInfo modes[2] = {
   { .clock = 24000, .hdisplay = SCREEN_W, .htotal = 768, .vdisplay = SCREEN_H, .vtotal = 521, .name = "720x480" },
   { .clock = 26200, .hdisplay = SCREEN_W, .htotal = 778, .vdisplay = SCREEN_H, .vtotal = 564, .name = "GB" },
};
static drmModeModeInfo mode_now;

static int64_t period(void)
{
   const drmModeModeInfo *m = mode_now.clock ? &mode_now : &modes[0];
   return (int64_t)m->htotal * m->vtotal * 1000 / m->clock;
}

static void fake_start(void)
{
   struct buffer *page = &fake.buffer[1];
   if (page->live)
      return;
   *page = (struct buffer){ .fb = 1, .width = SCREEN_W, .height = SCREEN_H, .pitch = SCREEN_W * 4,
      .format = DRM_FORMAT_XRGB8888, .size = SCREEN_W * SCREEN_H * 4, .live = true };
   page->map = malloc(page->size);
   memset(page->map, 0x55, page->size); /* the launcher's page is grey */
   fake.used = 2;
   mode_now  = modes[0];
}

#ifdef CHECK_PRELOAD
static int64_t fake_now(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return t.tv_sec * 1000000ll + t.tv_nsec / 1000;
}
static void fake_sleep_until(int64_t when)
{
   int64_t left = when - fake_now();
   if (left > 0)
      usleep((useconds_t)left);
}
#else
static int64_t fake_now(void) { return fake.clock; }
static void fake_sleep_until(int64_t when) { if (when > fake.clock) fake.clock = when; }
#endif

#ifdef CHECK_PRELOAD
void bird_fake_report(const char *path);
#endif

static uint64_t image_sum(uint64_t fb)
{
   uint64_t sum = 1469598103934665603ull;
   const struct buffer *b = &fake.buffer[fb & 63];
   size_t i;
   for (i = 0; fb && b->live && i + 8 <= b->size; i += 8)
      sum = (sum ^ *(const uint64_t*)(b->map + i)) * 1099511628211ull;
   return sum;
}

/* A refresh: the update that waits takes effect, and the picture it replaces
 * must not have been written while it was on the panel. */
static void fake_refresh(void)
{
   if (!fake.waiting || fake_now() < fake.due)
      return;
   if (fake.now.v[0][P_FB] && image_sum(fake.now.v[0][P_FB]) != fake.sum)
      fake.torn++;
   fake.now     = fake.next;
   fake.sum     = image_sum(fake.now.v[0][P_FB]);
   fake.waiting = false;
   fake.flips++;
#ifdef CHECK_PRELOAD
   if (fake.flips == 90 && getenv("BIRD_FAKE_SAVE"))
      bird_fake_report(getenv("BIRD_FAKE_SAVE"));
#endif
}

/* What drm_atomic_helper_check_plane_state() and sun50i_planes.c refuse. */
static int check(const struct state *s)
{
   int i;
   for (i = 0; i < 3; i++)
   {
      const uint64_t *v = s->v[i];
      const struct buffer *b = &fake.buffer[v[P_FB] & 63];
      if (!v[P_FB] != !v[P_CRTC])
         return EINVAL;
      if (!v[P_FB])
         continue;
      if (!b->live)
         return ENOENT;
      if (v[P_SX] + v[P_SW] > (uint64_t)b->width << 16 || v[P_SY] + v[P_SH] > (uint64_t)b->height << 16)
         return ENOSPC;
      if ((int64_t)v[P_X] < 0 || (int64_t)v[P_Y] < 0 || v[P_X] + v[P_W] > SCREEN_W || v[P_Y] + v[P_H] > SCREEN_H)
         return ERANGE;
      if (((v[P_SW] >> 16) != v[P_W] || (v[P_SH] >> 16) != v[P_H]) && (i || fake.no_scaler))
         return ERANGE;
      if (i == 0 && ((v[P_SW] >> 16) < 8 || (v[P_SH] >> 16) < 8))
         return EINVAL;
   }
   return 0;
}

struct request { int count; struct { uint32_t plane, prop; uint64_t value; } set[96]; };

drmModeAtomicReqPtr drmModeAtomicAlloc(void) { return calloc(1, sizeof(struct request)); }
void drmModeAtomicFree(drmModeAtomicReqPtr r) { free(r); }

int drmModeAtomicAddProperty(drmModeAtomicReqPtr r, uint32_t plane, uint32_t prop, uint64_t value)
{
   struct request *q = (struct request*)r;
   assert(plane >= 100 && plane < 103 && prop >= 200 && prop < 200 + PROPS && q->count < 96);
   q->set[q->count].plane   = plane - 100;
   q->set[q->count].prop    = prop - 200;
   q->set[q->count++].value = value;
   return q->count;
}

int drmModeAtomicCommit(int fd, const drmModeAtomicReqPtr r, uint32_t flags, void *user)
{
   const struct request *q = (const struct request*)r;
   struct state s;
   int i, error;
   (void)fd;
   fake_refresh();
   s = fake.waiting ? fake.next : fake.now;
   for (i = 0; i < q->count; i++)
      s.v[q->set[i].plane][q->set[i].prop] = q->set[i].value;
   error = fake.atomic ? check(&s) : EINVAL;
   if (!error && fake.dark && (flags & DRM_MODE_PAGE_FLIP_EVENT))
      error = EINVAL;
   if (flags & DRM_MODE_ATOMIC_TEST_ONLY)
   {
      fake.tests++;
      errno = error;
      return error ? -error : 0;
   }
   if (!error && fake.waiting)
   {
      if (flags & DRM_MODE_ATOMIC_NONBLOCK)
      {
         fake.busy++;
         error = EBUSY;
      }
      else
      {
         fake_sleep_until(fake.due);
         fake_refresh();
      }
   }
   if (error)
   {
      fake.refused++;
      errno = error;
      return -error;
   }
   fake.commits++;
   if (memcmp(&s.v[0][P_CRTC], &fake.now.v[0][P_CRTC], sizeof(uint64_t) * (P_TYPE - P_CRTC)))
      fake.reshapes++;
   fake.next    = s;
   fake.waiting = true;
   fake.due     = (fake_now() / period() + 1) * period();
   if (flags & DRM_MODE_PAGE_FLIP_EVENT)
   {
      fake.event = true;
      fake.user  = user;
   }
   if (!(flags & DRM_MODE_ATOMIC_NONBLOCK))
   {
      fake_sleep_until(fake.due);
      fake_refresh();
   }
   return 0;
}

static int fake_poll(struct pollfd *p, int timeout)
{
   p->revents = 0;
   if (!fake.event || (!timeout && fake_now() < fake.due))
   {
      if (timeout > 0)
         fake_sleep_until(fake_now() + timeout * 1000ll);
      return 0;
   }
   fake_sleep_until(fake.due);
   fake_refresh();
   p->revents = POLLIN;
   return 1;
}

int drmHandleEvent(int fd, drmEventContextPtr c)
{
   assert(fake.event);
   fake.event = false;
   c->page_flip_handler(fd, 0, (unsigned)(fake.due / 1000000), (unsigned)(fake.due % 1000000), fake.user);
   return 0;
}

int drmIoctl(int fd, unsigned long request, void *arg)
{
   (void)fd;
   if (request == DRM_IOCTL_MODE_CREATE_DUMB)
   {
      struct drm_mode_create_dumb *d = arg;
      uint32_t i;
      for (i = 2; i < 64 && (fake.buffer[i].live || fake.buffer[i].size); i++)
         ;
      assert(i < 64);
      d->pitch  = (d->width * d->bpp / 8 + 63) & ~63u;
      d->size   = d->pitch * d->height;
      d->handle = i;
      fake.buffer[i] = (struct buffer){ .width = d->width, .height = d->height, .pitch = d->pitch,
         .bpp = d->bpp, .size = d->size, .map = calloc(1, d->size) };
      fake.live++;
   }
   else if (request == DRM_IOCTL_MODE_MAP_DUMB)
      ((struct drm_mode_map_dumb*)arg)->offset = (uint64_t)((struct drm_mode_map_dumb*)arg)->handle << 32;
   else if (request == DRM_IOCTL_MODE_DESTROY_DUMB)
   {
      struct buffer *b = &fake.buffer[((struct drm_mode_destroy_dumb*)arg)->handle];
      assert(b->size && !b->live);
      free(b->map);
      memset(b, 0, sizeof(*b));
      fake.live--;
   }
   else
      return -1;
   return 0;
}

int drmModeAddFB2(int fd, uint32_t w, uint32_t h, uint32_t format, const uint32_t handles[4],
      const uint32_t pitches[4], const uint32_t offsets[4], uint32_t *id, uint32_t flags)
{
   struct buffer *b = &fake.buffer[handles[0]];
   (void)fd; (void)offsets; (void)flags;
   assert(w == b->width && h == b->height && pitches[0] == b->pitch);
   b->format = format;
   b->live   = true;
   *id = b->fb = handles[0];
   return 0;
}

/* The kernel turns a plane off when its picture goes. That is a flash. */
int drmModeRmFB(int fd, uint32_t id)
{
   int i;
   (void)fd;
   fake_refresh();
   for (i = 0; i < 3; i++)
      if (fake.now.v[i][P_FB] == id || (fake.waiting && fake.next.v[i][P_FB] == id))
      {
         fake.lost++;
         fake.now.v[i][P_FB]  = fake.now.v[i][P_CRTC]  = 0;
         fake.next.v[i][P_FB] = fake.next.v[i][P_CRTC] = 0;
      }
   fake.buffer[id].live = false;
   return 0;
}

static void *fake_map(off_t offset) { return fake.buffer[(uint64_t)offset >> 32].map; }

int drmSetClientCap(int fd, uint64_t cap, uint64_t value)
{
   (void)fd;
   fake_start();
   if (cap == DRM_CLIENT_CAP_ATOMIC)
      fake.atomic = value;
   return 0;
}
int drmSetMaster(int fd) { (void)fd; return 0; }
int drmDropMaster(int fd) { (void)fd; return 0; }

drmModeResPtr drmModeGetResources(int fd)
{
   static uint32_t crtcs[] = { CRTC }, connectors[] = { PANEL, TV }, encoders[] = { ENCODER };
   static drmModeRes r = { .count_crtcs = 1, .crtcs = crtcs, .count_connectors = 2,
      .connectors = connectors, .count_encoders = 1, .encoders = encoders };
   (void)fd;
   fake_start();
   return &r;
}
void drmModeFreeResources(drmModeResPtr r) { (void)r; }

drmModeConnectorPtr drmModeGetConnectorCurrent(int fd, uint32_t id)
{
   static drmModeConnector c[2];
   drmModeConnector *one = &c[id == TV];
   (void)fd;
   one->connector_id = id;
   one->encoder_id   = ENCODER;
   one->connection   = id == TV && !fake.tv ? DRM_MODE_DISCONNECTED : DRM_MODE_CONNECTED;
   one->count_modes  = id == TV ? 0 : 2;
   one->modes        = modes;
   return one;
}
drmModeConnectorPtr drmModeGetConnector(int fd, uint32_t id) { return drmModeGetConnectorCurrent(fd, id); }
void drmModeFreeConnector(drmModeConnectorPtr c) { (void)c; }

drmModeEncoderPtr drmModeGetEncoder(int fd, uint32_t id)
{
   static drmModeEncoder e = { .encoder_id = ENCODER, .crtc_id = CRTC, .possible_crtcs = 1 };
   (void)fd; (void)id;
   return &e;
}
void drmModeFreeEncoder(drmModeEncoderPtr e) { (void)e; }

drmModeCrtcPtr drmModeGetCrtc(int fd, uint32_t id)
{
   drmModeCrtc *c = calloc(1, sizeof(*c));
   (void)fd;
   c->crtc_id    = id;
   c->buffer_id  = (uint32_t)fake.now.v[1][P_FB];
   c->mode       = mode_now;
   c->mode_valid = 1;
   return c;
}
void drmModeFreeCrtc(drmModeCrtcPtr c) { free(c); }

int drmModeSetCrtc(int fd, uint32_t crtc, uint32_t fb, uint32_t x, uint32_t y,
      uint32_t *connectors, int count, drmModeModeInfoPtr mode)
{
   (void)fd; (void)x; (void)y;
   if (fake.waiting)
   {
      fake_sleep_until(fake.due);
      fake_refresh();
   }
   assert(crtc == CRTC && count == 1 && *connectors == PANEL && fake.buffer[fb].live);
   if (memcmp(&mode_now, mode, sizeof(*mode)))
      fake.modesets++;
   mode_now = *mode;
   fake.now.v[1][P_FB]   = fb;
   fake.now.v[1][P_CRTC] = CRTC;
   fake.now.v[1][P_SX]   = fake.now.v[1][P_SY] = fake.now.v[1][P_X] = fake.now.v[1][P_Y] = 0;
   fake.now.v[1][P_W]    = SCREEN_W;
   fake.now.v[1][P_H]    = SCREEN_H;
   fake.now.v[1][P_SW]   = SCREEN_W << 16;
   fake.now.v[1][P_SH]   = SCREEN_H << 16;
   return 0;
}

drmModePlaneResPtr drmModeGetPlaneResources(int fd)
{
   static uint32_t ids[] = { 101, 100, 102 };
   static drmModePlaneRes r = { .count_planes = 3, .planes = ids };
   (void)fd;
   return &r;
}
void drmModeFreePlaneResources(drmModePlaneResPtr r) { (void)r; }

drmModePlanePtr drmModeGetPlane(int fd, uint32_t id)
{
   static uint32_t video[] = { DRM_FORMAT_XRGB8888, DRM_FORMAT_RGB565 };
   static uint32_t page[]  = { DRM_FORMAT_XRGB8888, DRM_FORMAT_RGB565, DRM_FORMAT_RGBA4444 };
   static drmModePlane p[3];
   drmModePlane *one = &p[id - 100];
   (void)fd;
   one->plane_id       = id;
   one->possible_crtcs = 1;
   one->formats        = id == 100 ? video : page;
   one->count_formats  = id == 100 ? 2 : 3;
   return one;
}
void drmModeFreePlane(drmModePlanePtr p) { (void)p; }

drmModeObjectPropertiesPtr drmModeObjectGetProperties(int fd, uint32_t id, uint32_t type)
{
   static uint32_t ids[PROPS];
   static uint64_t values[PROPS];
   static drmModeObjectProperties o = { .props = ids, .prop_values = values };
   int i;
   (void)fd; (void)type;
   for (i = 0, o.count_props = 0; i < PROPS; i++)
      if (i != P_FILTER || (id == 100 && !fake.no_scaler))
      {
         ids[o.count_props]      = 200 + i;
         values[o.count_props++] = fake.now.v[id - 100][i];
      }
   return &o;
}
void drmModeFreeObjectProperties(drmModeObjectPropertiesPtr o) { (void)o; }

drmModePropertyPtr drmModeGetProperty(int fd, uint32_t id)
{
   static struct drm_mode_property_enum filters[] = { { 0, "Default" }, { 1, "Nearest Neighbor" } };
   static drmModePropertyRes p[PROPS];
   drmModePropertyRes *one = &p[id - 200];
   (void)fd;
   one->prop_id = id;
   strcpy(one->name, prop_names[id - 200]);
   one->count_enums = id - 200 == P_FILTER ? 2 : 0;
   one->enums       = filters;
   return one;
}
void drmModeFreeProperty(drmModePropertyPtr p) { (void)p; }

static uint32_t rgb(const struct buffer *b, uint32_t x, uint32_t y, unsigned *alpha)
{
   const uint8_t *row = b->map + (size_t)y * b->pitch;
   uint32_t v;
   *alpha = 15;
   if (b->format == DRM_FORMAT_XRGB8888)
      return ((const uint32_t*)row)[x] & 0xffffff;
   v = ((const uint16_t*)row)[x];
   if (b->format == DRM_FORMAT_RGB565)
      return (v >> 11) * 255 / 31 << 16 | (v >> 5 & 63) * 255 / 63 << 8 | (v & 31) * 255 / 31;
   *alpha = v & 15;
   return (v >> 12) * 17 << 16 | (v >> 8 & 15) * 17 << 8 | (v >> 4 & 15) * 17;
}

/* What one pixel of the panel shows: three planes, bottom to top. */
static uint32_t shown(uint32_t x, uint32_t y)
{
   uint32_t out = 0;
   int i, c;
   fake_refresh();
   for (i = 0; i < 3; i++)
   {
      const uint64_t *v = fake.now.v[i];
      uint32_t in, w = (uint32_t)v[P_W], h = (uint32_t)v[P_H], mix = 0;
      unsigned alpha;
      if (!v[P_FB] || x < v[P_X] || y < v[P_Y] || x >= v[P_X] + w || y >= v[P_Y] + h)
         continue;
      in = rgb(&fake.buffer[v[P_FB]],
            (uint32_t)((v[P_SX] >> 16) + (2 * (x - v[P_X]) + 1) * (v[P_SW] >> 16) / (2 * w)),
            (uint32_t)((v[P_SY] >> 16) + (2 * (y - v[P_Y]) + 1) * (v[P_SH] >> 16) / (2 * h)), &alpha);
      for (c = 0; c < 24; c += 8)
         mix |= ((in >> c & 255) * alpha + (out >> c & 255) * (15 - alpha)) / 15 << c;
      out = mix;
   }
   return out;
}

#ifdef CHECK_PRELOAD
/* ---- Under a whole RetroArch. BIRD_FAKE holds words: noscaler, tv. ---- */
#include <dlfcn.h>
#include <sys/syscall.h>

static int card = -1;

static int open_card(const char *path)
{
   const char *how = getenv("BIRD_FAKE");
   if (strcmp(path, "/dev/dri/card0"))
      return -2;
   if (how)
   {
      fake.no_scaler = strstr(how, "noscaler");
      fake.tv        = strstr(how, "tv");
   }
   return card = (int)syscall(SYS_openat, AT_FDCWD, "/dev/null", O_RDWR | O_CLOEXEC, 0);
}
int open(const char *path, int flags, ...)
{
   va_list a;
   int mode, fd = open_card(path);
   va_start(a, flags);
   mode = va_arg(a, int);
   va_end(a);
   return fd != -2 ? fd : (int)syscall(SYS_openat, AT_FDCWD, path, flags, mode);
}
int open64(const char *path, int flags, ...)
{
   va_list a;
   int mode;
   va_start(a, flags);
   mode = va_arg(a, int);
   va_end(a);
   return open(path, flags, mode);
}
void *mmap(void *at, size_t size, int prot, int flags, int fd, off_t offset)
{
   return fd >= 0 && fd == card && offset ? fake_map(offset)
      : (void*)syscall(SYS_mmap, at, size, prot, flags, fd, offset);
}
void *mmap64(void *at, size_t size, int prot, int flags, int fd, off64_t offset)
{
   return mmap(at, size, prot, flags, fd, offset);
}
int munmap(void *at, size_t size)
{
   int i;
   for (i = 1; i < 64; i++)
      if (fake.buffer[i].map == at && at)
         return 0;
   return (int)syscall(SYS_munmap, at, size);
}
int poll(struct pollfd *p, nfds_t n, int timeout)
{
   struct timespec t = { timeout / 1000, timeout % 1000 * 1000000l };
   if (n == 1 && p->fd == card && card >= 0)
      return fake_poll(p, timeout);
   return (int)syscall(SYS_ppoll, p, n, timeout < 0 ? NULL : &t, NULL, 0);
}

/* Save the panel and print the counters: at the end, for a test core that finds
 * this by name, and at the 90th refresh into the file BIRD_FAKE_SAVE names. */
void bird_fake_report(const char *path)
{
   FILE *f = path ? fopen(path, "wb") : NULL;
   uint32_t x, y;
   if (f)
   {
      fprintf(f, "P6\n%d %d\n255\n", SCREEN_W, SCREEN_H);
      for (y = 0; y < SCREEN_H; y++)
         for (x = 0; x < SCREEN_W; x++)
         {
            uint32_t c = shown(x, y);
            fputc(c >> 16 & 255, f);
            fputc(c >> 8 & 255, f);
            fputc(c & 255, f);
         }
      fclose(f);
   }
   fprintf(stderr, "FAKE flips %u commits %u reshapes %u torn %u lost %u refused %u busy %u modesets %u live %u"
         " game %d page %d text %d\n",
         fake.flips, fake.commits, fake.reshapes, fake.torn, fake.lost, fake.refused, fake.busy,
         fake.modesets, fake.live, (int)fake.now.v[0][P_FB], (int)fake.now.v[1][P_FB], (int)fake.now.v[2][P_FB]);
}
__attribute__((destructor)) static void fake_end(void) { if (card >= 0) bird_fake_report(NULL); }

#else
/* ---- The engine's own checks ---- */
#define poll(p, n, t) fake_poll(p, t)
#define mmap(a, s, p, f, fd, o) fake_map(o)
static void fake_unmap(void *at, size_t size) { (void)at; (void)size; }
#define munmap fake_unmap
#include "bird-plane.h"

static uint32_t core[512 * 512]; /* a core's own memory, wider than the picture */

static uint32_t colour(uint32_t x, uint32_t y, unsigned frame)
{
   return ((x * 7 + frame * 31) & 255) << 16 | ((y * 5 + x) & 255) << 8 | ((x ^ y ^ frame) & 255);
}

static void draw(void *to, size_t pitch, uint32_t format, uint32_t w, uint32_t h, unsigned frame)
{
   uint32_t x, y;
   for (y = 0; y < h; y++)
      for (x = 0; x < w; x++)
      {
         uint32_t c = colour(x, y, frame);
         if (format == DRM_FORMAT_XRGB8888)
            ((uint32_t*)((uint8_t*)to + y * pitch))[x] = c;
         else
            ((uint16_t*)((uint8_t*)to + y * pitch))[x] =
               (uint16_t)((c >> 19 & 31) << 11 | (c >> 10 & 63) << 5 | (c >> 3 & 31));
      }
}

/* Every pixel of the panel against the pattern, black outside the picture. */
static void look(uint32_t format, const struct bird_shape *s, unsigned frame)
{
   uint32_t x, y, black = 0;
   for (y = 0; y < SCREEN_H; y++)
      for (x = 0; x < SCREEN_W; x++)
      {
         uint32_t want = 0, got = shown(x, y);
         if ((int32_t)x >= s->x && (int32_t)y >= s->y && x < s->x + s->w && y < s->y + s->h)
         {
            want = colour(s->src_x + (2 * (x - s->x) + 1) * s->src_w / (2 * s->w),
                          s->src_y + (2 * (y - s->y) + 1) * s->src_h / (2 * s->h), frame);
            if (format == DRM_FORMAT_RGB565)
               want = (want >> 19 & 31) * 255 / 31 << 16 | (want >> 10 & 63) * 255 / 63 << 8 |
                      (want >> 3 & 31) * 255 / 31;
         }
         else
            black++;
         if (want != got)
         {
            printf("pixel %u,%u of frame %u: %06x, not %06x\n", x, y, frame, got, want);
            exit(1);
         }
      }
   assert(black == SCREEN_W * SCREEN_H - s->w * s->h);
}

static struct bird_shape middle(uint32_t w, uint32_t h, uint32_t out_w, uint32_t out_h)
{
   struct bird_shape s;
   memset(&s, 0, sizeof(s));
   s.src_w = w;
   s.src_h = h;
   s.w     = out_w;
   s.h     = out_h;
   s.x     = (int32_t)(SCREEN_W - out_w) / 2;
   s.y     = (int32_t)(SCREEN_H - out_h) / 2;
   return s;
}

static void fresh(void)
{
   uint32_t i;
   static struct display clean;
   static bool saved;
   if (!saved)
      clean = fake;
   saved = true;
   for (i = 1; i < 64; i++)
      free(fake.buffer[i].map);
   fake = clean;
   fake_start();
}

static void clean_so_far(void)
{
   assert(!fake.torn && !fake.lost && !fake.refused && !fake.busy);
}

/* A whole game: open, 60 pictures copied or drawn in place, close. */
static void play(uint32_t format, unsigned images, uint32_t w, uint32_t h,
      uint32_t out_w, uint32_t out_h, bool in_place, bool new_mode)
{
   struct bird_plane p;
   struct bird_shape s = middle(w, h, out_w, out_h);
   unsigned frame, bytes = format == DRM_FORMAT_XRGB8888 ? 4 : 2;
   int64_t began;

   fresh();
   assert(bird_plane_open(&p, 5, CRTC, PANEL, &modes[new_mode], new_mode, format, images, w, h, &s));
   assert(fake.modesets == new_mode);
   bird_plane_wait(&p, true);
   assert(shown(0, 0) == 0x555555);      /* the launcher's page until the first picture */
   began = fake.clock;
   for (frame = 1; frame <= 60; frame++)
   {
      if (in_place)
      {
         size_t pitch;
         uint8_t *to = bird_plane_draw(&p, w, h, &pitch);
         assert(to);
         draw(to, pitch, format, w, h, frame);
         fake.clock += 4000;             /* the core's work */
         assert(bird_plane_present(&p, to, w, h, pitch, &s, true));
      }
      else
      {
         draw(core, 512 * bytes, format, w, h, frame);
         fake.clock += 4000;
         assert(bird_plane_present(&p, core, w, h, 512 * bytes, &s, true));
      }
      if (images == 2)
         assert(!p.pending);             /* the panel has it when the call returns */
      if (frame == 1 || frame == 60)
      {
         bird_plane_wait(&p, true);
         look(format, &s, frame);
      }
   }
   assert((fake.clock - began + period() / 2) / period() == 60 && !p.late);
   assert(fake.commits == 61 && fake.reshapes == 1); /* one update a picture, sized once */
   assert(p.direct == (in_place ? 60 : 0));
   assert(p.copied == (in_place ? 0 : (uint64_t)w * h * bytes * 60));
   clean_so_far();
   /* What drm_restore_crtc() does, then the end. */
   drmModeSetCrtc(5, CRTC, 1, 0, 0, &p.connector, 1, &modes[0]);
   bird_plane_close(&p);
   assert(shown(100, 100) == 0x555555 && !fake.now.v[0][P_FB] && !fake.now.v[2][P_FB]);
   assert(!fake.live);
   clean_so_far();
   printf("%s %3ux%-3u to %3ux%-3u %u images %s: 60 pictures, 1 update and %6u bytes each\n",
         bytes == 4 ? "XRGB8888" : "RGB565  ", w, h, out_w, out_h, images,
         in_place ? "in place" : "copied  ", in_place ? 0 : w * h * bytes);
}

/* The picture grows, shrinks and is cut; the core skips and the pace is free. */
static void change(void)
{
   struct bird_plane p;
   struct bird_shape a = middle(256, 224, 584, 480), b = middle(512, 448, 548, 480), c = b;
   size_t pitch;
   uint8_t *to;
   unsigned i;

   fresh();
   assert(bird_plane_open(&p, 5, CRTC, PANEL, &modes[0], false, DRM_FORMAT_RGB565, 3, 256, 224, &a));
   for (i = 1; i < 5; i++)
   {
      draw(core, 1024, DRM_FORMAT_RGB565, 256, 224, i);
      assert(bird_plane_present(&p, core, 256, 224, 1024, &a, true));
   }
   draw(core, 1024, DRM_FORMAT_RGB565, 512, 448, 5);
   assert(bird_plane_present(&p, core, 512, 448, 1024, &b, true));
   bird_plane_wait(&p, true);
   look(DRM_FORMAT_RGB565, &b, 5);
   assert(fake.live == 3);                       /* the small ones went */

   assert(bird_plane_present(&p, NULL, 512, 448, 0, &b, true)); /* the core skipped */
   bird_plane_wait(&p, true);
   look(DRM_FORMAT_RGB565, &b, 5);
   assert(p.repeated == 1);

   to = bird_plane_draw(&p, 256, 224, &pitch);   /* small again, in the wide images */
   draw(to, pitch, DRM_FORMAT_RGB565, 256, 224, 6);
   assert(bird_plane_present(&p, to, 256, 224, pitch, &a, true));
   bird_plane_wait(&p, true);
   look(DRM_FORMAT_RGB565, &a, 6);
   assert(fake.live == 3);

   c.src_x = 16; c.src_w = 480; c.src_y = 4; c.src_h = 440; /* overscale cuts whole pixels */
   draw(core, 1024, DRM_FORMAT_RGB565, 512, 448, 7);
   assert(bird_plane_present(&p, core, 512, 448, 1024, &c, true));
   bird_plane_wait(&p, true);
   look(DRM_FORMAT_RGB565, &c, 7);

   /* Fast forward: pictures the panel has no time for are dropped, not waited for. */
   {
      int64_t began = fake.clock;
      unsigned sent = 0;
      for (i = 0; i < 300; i++)
      {
         fake.clock += 1000;
         sent += bird_plane_present(&p, core, 512, 448, 1024, &c, false);
      }
      assert(fake.clock - began == 300000 && sent >= 17 && sent <= 20);
   }
   assert(!bird_plane_draw(&p, 4, 4, &pitch));
   clean_so_far();

   /* The panel goes off and comes back. */
   bird_plane_wait(&p, true);
   fake.dark = true;
   assert(!bird_plane_present(&p, core, 512, 448, 1024, &c, true) && p.failed == 1);
   fake.dark = false;
   assert(bird_plane_present(&p, core, 512, 448, 1024, &c, true));
   bird_plane_wait(&p, true);
   fake.event = false; fake.waiting = false; p.pending = true; p.queued = p.front; /* a lost event */
   assert(bird_plane_wait(&p, true) && p.failed == 2);
   drmModeSetCrtc(5, CRTC, 1, 0, 0, &p.connector, 1, &modes[0]);
   bird_plane_close(&p);
   assert(!fake.live && !fake.lost && !fake.torn);
}

/* The menu over a paused game, and messages over a running one. */
static void above(void)
{
   struct bird_plane p;
   struct bird_shape s = middle(160, 144, 533, 480);
   size_t pitch;
   uint16_t *to;
   unsigned i, reshapes;

   fresh();
   assert(bird_plane_open(&p, 5, CRTC, PANEL, &modes[0], false, DRM_FORMAT_RGB565, 2, 160, 144, &s));
   draw(core, 1024, DRM_FORMAT_RGB565, 160, 144, 1);
   assert(bird_plane_present(&p, core, 160, 144, 1024, &s, true));
   assert(!fake.now.v[1][P_FB] && !fake.now.v[2][P_FB]); /* one plane in play */

   to = bird_plane_menu_page(&p, &pitch);
   for (i = 0; i < SCREEN_H * pitch / 2; i++)
      to[i] = 0xf00f;
   for (i = 0; i < 100; i++)
      to[i] = 0;                                        /* see-through */
   bird_plane_menu(&p, true);
   assert(bird_plane_present(&p, NULL, 160, 144, 0, &s, true));
   assert(shown(0, 0) == 0 && shown(360, 240) == 0xff0000);
   to = bird_plane_menu_page(&p, &pitch);                /* the cursor moves: the other page */
   for (i = 0; i < SCREEN_H * pitch / 2; i++)
      to[i] = 0x0f08;
   bird_plane_menu(&p, true);
   assert(shown(360, 240) == 0xff0000);
   assert(bird_plane_present(&p, NULL, 160, 144, 0, &s, true));
   {
      uint32_t under = colour(80, 72, 1), c = shown(360, 240);
      under = (under >> 10 & 63) * 255 / 63;
      assert((c >> 8 & 255) == (255 * 8 + under * 7) / 15); /* half through */
   }
   bird_plane_menu(&p, false);
   draw(core, 1024, DRM_FORMAT_RGB565, 160, 144, 2);
   assert(bird_plane_present(&p, core, 160, 144, 1024, &s, true));
   look(DRM_FORMAT_RGB565, &s, 2);
   assert(fake.live == 2);                              /* the pages' memory went back */

   to = bird_plane_text(&p, 440, 36, &pitch);
   to[40 * 1] = 0xffff;
   assert(bird_plane_present(&p, NULL, 160, 144, 0, &s, true));
   assert(shown(40, 440) == 0xffffff && shown(41, 440) == 0 && fake.now.v[2][P_FB]);
   reshapes = fake.reshapes;
   to = bird_plane_text(&p, 440, 36, &pitch);
   to[40] = 0;                                          /* gone, with nothing to send */
   look(DRM_FORMAT_RGB565, &s, 2);
   assert(bird_plane_present(&p, core, 160, 144, 1024, &s, true) && fake.reshapes == reshapes);
   clean_so_far();
   drmModeSetCrtc(5, CRTC, 1, 0, 0, &p.connector, 1, &modes[0]);
   bird_plane_close(&p);
   assert(!fake.live);
   clean_so_far();
}

/* A kernel without the patch: nothing changes and the ordinary driver starts. */
static void refuse(void)
{
   struct bird_plane p;
   struct bird_shape s = middle(160, 144, 533, 480);
   struct state before;
   fresh();
   before         = fake.now;
   fake.no_scaler = true;
   assert(!bird_plane_open(&p, 5, CRTC, PANEL, &modes[1], true, DRM_FORMAT_RGB565, 2, 160, 144, &s));
   assert(!memcmp(&before, &fake.now, sizeof(before)) && !fake.commits && !fake.modesets && !fake.live);
   assert(!fake.atomic);
}

int main(void)
{
   static const uint32_t formats[] = { DRM_FORMAT_RGB565, DRM_FORMAT_XRGB8888 };
   unsigned i, n;
   for (i = 0; i < 2; i++)
      for (n = 1; n <= 4; n++)
         play(formats[i], n % 2 ? 2 : 3, 160, 120, 160 * n, 120 * n, n > 2, n == 4);
   play(DRM_FORMAT_RGB565,   2, 160, 144, 533, 480, false, true);
   play(DRM_FORMAT_RGB565,   3, 240, 160, 720, 480, false, true);
   play(DRM_FORMAT_RGB565,   2, 256, 224, 584, 480, false, false);
   play(DRM_FORMAT_XRGB8888, 2, 256, 240, 640, 480, true,  false);
   change();
   above();
   refuse();
   puts("plane driver: ok");
   return 0;
}
#endif
