/* Offline lab only. What frame-cost.py's RetroArch sees of an RG34XX-SP: one 720x480
 * panel whose flips end at once, and the H700 gamepad behind a named pipe. Mesa's own
 * panfrost_noop drm-shim supplies the GPU. Preload this before it. Sound goes to a
 * PipeWire stream that takes 512 samples whenever the frontend waits for room. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <linux/input.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <libudev.h>
#include <pipewire/pipewire.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

static drmModeModeInfo mode = {
    .clock = 26000, .hdisplay = 720, .hsync_start = 746, .hsync_end = 758, .htotal = 813,
    .vdisplay = 480, .vsync_start = 495, .vsync_end = 498, .vtotal = 533, .vrefresh = 60,
    .type = DRM_MODE_TYPE_PREFERRED | DRM_MODE_TYPE_DRIVER, .name = "720x480",
};
static void *waiting;
static uint32_t buffers;

static uint32_t *id(uint32_t value)
{
    uint32_t *p = malloc(sizeof(*p));
    if (p) *p = value;
    return p;
}

drmModeResPtr drmModeGetResources(int fd)
{
    drmModeResPtr r = calloc(1, sizeof(*r));
    (void)fd;
    r->count_crtcs = r->count_connectors = r->count_encoders = 1;
    r->crtcs = id(1);
    r->encoders = id(2);
    r->connectors = id(3);
    r->max_width = r->max_height = 4096;
    return r;
}

void drmModeFreeResources(drmModeResPtr r)
{
    free(r->crtcs); free(r->encoders); free(r->connectors); free(r);
}

drmModeConnectorPtr drmModeGetConnector(int fd, uint32_t connector)
{
    drmModeConnectorPtr c = calloc(1, sizeof(*c));
    (void)fd;
    c->connector_id = connector;
    c->encoder_id = 2;
    c->connector_type = DRM_MODE_CONNECTOR_DPI;
    c->connector_type_id = 1;
    c->connection = DRM_MODE_CONNECTED;
    c->count_modes = c->count_encoders = 1;
    c->modes = malloc(sizeof(mode));
    memcpy(c->modes, &mode, sizeof(mode));
    c->encoders = id(2);
    return c;
}

drmModeConnectorPtr drmModeGetConnectorCurrent(int fd, uint32_t connector)
{
    return drmModeGetConnector(fd, connector);
}

void drmModeFreeConnector(drmModeConnectorPtr c)
{
    if (!c) return;
    free(c->modes); free(c->encoders); free(c);
}

drmModeEncoderPtr drmModeGetEncoder(int fd, uint32_t encoder)
{
    drmModeEncoderPtr e = calloc(1, sizeof(*e));
    (void)fd;
    e->encoder_id = encoder;
    e->crtc_id = e->possible_crtcs = 1;
    return e;
}

void drmModeFreeEncoder(drmModeEncoderPtr e) { free(e); }

drmModeCrtcPtr drmModeGetCrtc(int fd, uint32_t crtc)
{
    drmModeCrtcPtr c = calloc(1, sizeof(*c));
    (void)fd;
    c->crtc_id = crtc;
    c->width = mode.hdisplay;
    c->height = mode.vdisplay;
    c->mode_valid = 1;
    c->mode = mode;
    return c;
}

void drmModeFreeCrtc(drmModeCrtcPtr c) { free(c); }

int drmModeSetCrtc(int fd, uint32_t crtc, uint32_t buffer, uint32_t x, uint32_t y,
                   uint32_t *connectors, int count, drmModeModeInfoPtr m)
{
    (void)fd; (void)crtc; (void)buffer; (void)x; (void)y; (void)connectors; (void)count; (void)m;
    return 0;
}

int drmModeAddFB(int fd, uint32_t width, uint32_t height, uint8_t depth, uint8_t bpp,
                 uint32_t pitch, uint32_t handle, uint32_t *buffer)
{
    (void)fd; (void)width; (void)height; (void)depth; (void)bpp; (void)pitch; (void)handle;
    *buffer = 10 + ++buffers;
    return 0;
}

int drmModeRmFB(int fd, uint32_t buffer) { (void)fd; (void)buffer; return 0; }
int drmSetMaster(int fd) { (void)fd; return 0; }
int drmDropMaster(int fd) { (void)fd; return 0; }

int drmModePageFlip(int fd, uint32_t crtc, uint32_t buffer, uint32_t flags, void *data)
{
    (void)fd; (void)crtc; (void)buffer; (void)flags;
    waiting = data;
    return 0;
}

int drmHandleEvent(int fd, drmEventContextPtr context)
{
    void *data = waiting;
    waiting = NULL;
    if (data && context->page_flip_handler) context->page_flip_handler(fd, 0, 0, 0, data);
    return 0;
}

/* The pad. libudev lists one joystick, at the pipe named by BIRD_LAB_PAD. */
struct udev_enumerate { int pad; };
static int one;
static struct udev_enumerate listed;
#define ONE(type) ((type *)&one)

struct udev *udev_new(void) { return ONE(struct udev); }
struct udev *udev_unref(struct udev *u) { (void)u; return NULL; }
struct udev_enumerate *udev_enumerate_new(struct udev *u) { (void)u; listed.pad = 0; return &listed; }
struct udev_enumerate *udev_enumerate_unref(struct udev_enumerate *e) { (void)e; return NULL; }
int udev_enumerate_add_match_subsystem(struct udev_enumerate *e, const char *s) { (void)e; (void)s; return 0; }
int udev_enumerate_scan_devices(struct udev_enumerate *e) { (void)e; return 0; }

int udev_enumerate_add_match_property(struct udev_enumerate *e, const char *name, const char *value)
{
    (void)value;
    e->pad = !strcmp(name, "ID_INPUT_JOYSTICK");
    return 0;
}

struct udev_list_entry *udev_enumerate_get_list_entry(struct udev_enumerate *e)
{
    return e->pad ? ONE(struct udev_list_entry) : NULL;
}

struct udev_list_entry *udev_list_entry_get_next(struct udev_list_entry *e) { (void)e; return NULL; }
const char *udev_list_entry_get_name(struct udev_list_entry *e) { (void)e; return "pad"; }
struct udev_device *udev_device_new_from_syspath(struct udev *u, const char *p) { (void)u; (void)p; return ONE(struct udev_device); }
struct udev_device *udev_device_unref(struct udev_device *d) { (void)d; return NULL; }
const char *udev_device_get_devnode(struct udev_device *d) { (void)d; return getenv("BIRD_LAB_PAD"); }
const char *udev_device_get_syspath(struct udev_device *d) { (void)d; return "/sys/pad"; }

const char *udev_device_get_property_value(struct udev_device *d, const char *name)
{
    (void)d;
    return !strcmp(name, "ID_INPUT_JOYSTICK") ? "1" : NULL;
}

struct udev_device *udev_device_get_parent_with_subsystem_devtype(struct udev_device *d, const char *s, const char *t)
{
    (void)d; (void)s; (void)t;
    return NULL;
}

/* RetroArch takes device number 0, which every pipe has, for one it already opened. */
static int numbered(int (*next)(const void *, struct stat *), const void *what, struct stat *st)
{
    int result = next(what, st);
    if (!result && S_ISFIFO(st->st_mode)) st->st_rdev = makedev(13, 68);
    return result;
}

static int real_fstat(const void *fd, struct stat *st)
{
    static int (*next)(int, struct stat *);
    if (!next) next = dlsym(RTLD_NEXT, "fstat");
    return next(*(const int *)fd, st);
}

static int real_stat(const void *path, struct stat *st)
{
    static int (*next)(const char *, struct stat *);
    if (!next) next = dlsym(RTLD_NEXT, "stat");
    return next(path, st);
}

int fstat(int fd, struct stat *st) { return numbered(real_fstat, &fd, st); }
int stat(const char *path, struct stat *st) { return numbered(real_stat, path, st); }
int fstat64(int fd, struct stat64 *st) { return fstat(fd, (struct stat *)st); }     /* one layout here */
int stat64(const char *path, struct stat64 *st) { return stat(path, (struct stat *)st); }

int ioctl(int fd, unsigned long request, ...)
{
    static int (*next)(int, unsigned long, ...);
    static const int keys[] = {304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318, 544, 545, 546, 547};
    struct stat st;
    va_list args;
    va_start(args, request);
    void *data = va_arg(args, void *);
    va_end(args);
    if (_IOC_TYPE(request) != 'E' || fstat(fd, &st) || !S_ISFIFO(st.st_mode)) {
        if (!next) next = dlsym(RTLD_NEXT, "ioctl");
        return next(fd, request, data);
    }
    unsigned number = _IOC_NR(request), size = _IOC_SIZE(request);
    unsigned char *bits = data;
    if (number == _IOC_NR(EVIOCGNAME(0))) {
        strncpy(data, "H700 Gamepad", size);
        return 13;
    }
    if (number == _IOC_NR(EVIOCGID)) {
        *(struct input_id *)data = (struct input_id){0x19, 0x484b, 0x14df, 0x100};
        return 0;
    }
    if (number == _IOC_NR(EVIOCGBIT(EV_KEY, 0))) {
        memset(data, 0, size);
        for (unsigned i = 0; i < sizeof(keys) / sizeof(*keys); ++i) bits[keys[i] / 8] |= 1 << keys[i] % 8;
        return size;
    }
    if (number == _IOC_NR(EVIOCGBIT(EV_ABS, 0))) {
        memset(data, 0, size);
        bits[0] = 1 << ABS_X | 1 << ABS_Y | 1 << ABS_RX | 1 << ABS_RY;
        return size;
    }
    if (number == _IOC_NR(EVIOCGBIT(0, 0))) {
        memset(data, 0, size);
        bits[0] = 1 << EV_KEY | 1 << EV_ABS;
        return size;
    }
    if (number >= 0x40 && number < 0x80) {
        *(struct input_absinfo *)data = (struct input_absinfo){.minimum = -32767, .maximum = 32767};
        return 0;
    }
    return -1;
}

/* Sound. No threads: the frontend's own callback runs while it waits, so its cost and
 * order are the same on every run. The PipeWire library itself is not counted. */
static struct {
    const struct pw_stream_events *events;
    void *data;
    enum pw_stream_state state;
    float samples[512 * 2];
    struct spa_chunk chunk;
    struct spa_data plane;
    struct spa_buffer buffer;
    struct pw_buffer lent;
} stream;
static const struct pw_core_events *core_events;
static void *core_data;

static int core_listen(void *object, struct spa_hook *hook, const struct pw_core_events *events, void *data)
{
    (void)object; (void)hook;
    core_events = events;
    core_data = data;
    return 0;
}

static int core_sync(void *object, uint32_t number, int sequence)
{
    (void)object;
    core_events->done(core_data, number, sequence + 1);
    return sequence + 1;
}

static int registry_listen(void *object, struct spa_hook *hook, const struct pw_registry_events *events, void *data)
{
    (void)object; (void)hook; (void)events; (void)data;
    return 0;
}

static const struct pw_registry_methods registry_methods = {PW_VERSION_REGISTRY_METHODS, .add_listener = registry_listen};
static struct { struct spa_interface face; } registry = {{PW_TYPE_INTERFACE_Registry, PW_VERSION_REGISTRY, {&registry_methods, &registry}}};

static struct pw_registry *core_registry(void *object, uint32_t version, size_t size)
{
    (void)object; (void)version; (void)size;
    return (struct pw_registry *)&registry;
}

static const struct pw_core_methods core_methods = {
    PW_VERSION_CORE_METHODS, .add_listener = core_listen, .sync = core_sync, .get_registry = core_registry,
};
static struct { struct spa_interface face; } core = {{PW_TYPE_INTERFACE_Core, PW_VERSION_CORE, {&core_methods, &core}}};

static void stream_state(enum pw_stream_state state)
{
    enum pw_stream_state old = stream.state;
    stream.state = state;
    if (stream.events && stream.events->state_changed) stream.events->state_changed(stream.data, old, state, NULL);
}

void pw_init(int *argc, char ***argv) { (void)argc; (void)argv; }
void pw_deinit(void) {}
struct pw_thread_loop *pw_thread_loop_new(const char *n, const struct spa_dict *d) { (void)n; (void)d; return ONE(struct pw_thread_loop); }
void pw_thread_loop_destroy(struct pw_thread_loop *l) { (void)l; }
struct pw_loop *pw_thread_loop_get_loop(struct pw_thread_loop *l) { (void)l; return ONE(struct pw_loop); }
int pw_thread_loop_start(struct pw_thread_loop *l) { (void)l; return 0; }
void pw_thread_loop_stop(struct pw_thread_loop *l) { (void)l; }
void pw_thread_loop_lock(struct pw_thread_loop *l) { (void)l; }
void pw_thread_loop_unlock(struct pw_thread_loop *l) { (void)l; }
void pw_thread_loop_signal(struct pw_thread_loop *l, bool w) { (void)l; (void)w; }
int pw_thread_loop_timed_wait(struct pw_thread_loop *l, int s) { (void)l; (void)s; return 0; }

void pw_thread_loop_wait(struct pw_thread_loop *l)
{
    (void)l;
    stream.events->process(stream.data);
}

struct pw_context *pw_context_new(struct pw_loop *l, struct pw_properties *p, size_t n) { (void)l; (void)p; (void)n; return ONE(struct pw_context); }
void pw_context_destroy(struct pw_context *c) { (void)c; }
struct pw_core *pw_context_connect(struct pw_context *c, struct pw_properties *p, size_t n) { (void)c; (void)p; (void)n; return (struct pw_core *)&core; }
int pw_core_disconnect(struct pw_core *c) { (void)c; return 0; }
void pw_proxy_destroy(struct pw_proxy *p) { (void)p; }
struct pw_properties *pw_properties_new(const char *key, ...) { (void)key; return ONE(struct pw_properties); }
int pw_properties_set(struct pw_properties *p, const char *k, const char *v) { (void)p; (void)k; (void)v; return 1; }
int pw_properties_setf(struct pw_properties *p, const char *k, const char *f, ...) { (void)p; (void)k; (void)f; return 1; }

struct pw_stream *pw_stream_new(struct pw_core *c, const char *n, struct pw_properties *p)
{
    (void)c; (void)n; (void)p;
    stream.plane = (struct spa_data){.maxsize = sizeof(stream.samples), .data = stream.samples, .chunk = &stream.chunk};
    stream.buffer = (struct spa_buffer){.n_datas = 1, .datas = &stream.plane};
    stream.lent.buffer = &stream.buffer;
    return (struct pw_stream *)&stream;
}

void pw_stream_add_listener(struct pw_stream *s, struct spa_hook *h, const struct pw_stream_events *e, void *d)
{
    (void)s; (void)h;
    stream.events = e;
    stream.data = d;
}

int pw_stream_connect(struct pw_stream *s, enum pw_direction d, uint32_t t, enum pw_stream_flags f,
                      const struct spa_pod **p, uint32_t n)
{
    (void)s; (void)d; (void)t; (void)f; (void)p; (void)n;
    stream_state(PW_STREAM_STATE_STREAMING);
    return 0;
}

int pw_stream_set_active(struct pw_stream *s, bool active)
{
    (void)s;
    stream_state(active ? PW_STREAM_STATE_STREAMING : PW_STREAM_STATE_PAUSED);
    return 0;
}

void pw_stream_destroy(struct pw_stream *s)
{
    (void)s;
    if (stream.events && stream.events->destroy) stream.events->destroy(stream.data);
    stream.events = NULL;
}

enum pw_stream_state pw_stream_get_state(struct pw_stream *s, const char **e) { (void)s; if (e) *e = NULL; return stream.state; }
const char *pw_stream_state_as_string(enum pw_stream_state s) { (void)s; return "lab"; }
struct pw_buffer *pw_stream_dequeue_buffer(struct pw_stream *s) { (void)s; return &stream.lent; }
int pw_stream_queue_buffer(struct pw_stream *s, struct pw_buffer *b) { (void)s; (void)b; return 0; }
