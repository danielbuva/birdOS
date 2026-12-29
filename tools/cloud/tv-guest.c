/* The guest of check-tv.py: a program that draws on the panel as a game does,
 * while a TV comes and goes. It only knows card1 and never learns of the TV. */
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sound/asound.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define PLUG    0x01fffffc      /* the board model's TV, see h700-tv.patch */
#define PORTS   0x0651001c      /* which engine feeds which controller */
#define LCD_IRQ 0x06511004
#define TV_CTL  0x06515000
#define PLL_AUDIO  0x03001078
#define PLL_VIDEO0 0x03001040
#define CLK_LCD 0x03001b60
#define LIGHT   0x0300a064      /* the first PWM: how much of each cycle the panel is lit */

static int mem, card;
static uint32_t crtc, connector, fb[2];
static struct drm_mode_modeinfo mode;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static volatile int stop, flips, lost;
static volatile double longest, last;

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static volatile uint32_t *word(uint64_t at)
{
    char *page = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, mem, at & ~4095ull);
    if (page == MAP_FAILED) { perror("mmap"); exit(1); }
    return (volatile uint32_t *)(page + (at & 4095));
}
static uint32_t peek(uint64_t at)
{
    volatile uint32_t *w = word(at);
    uint32_t v = *w;
    munmap((void *)((uintptr_t)w & ~4095ul), 4096);
    return v;
}
static void plug(uint32_t how)
{
    volatile uint32_t *w = word(PLUG);
    *w = how;
    munmap((void *)((uintptr_t)w & ~4095ul), 4096);
}

static const char *text(const char *path)
{
    static char b[8][64];
    static int n;
    char *at = b[n++ & 7];
    int fd = open(path, O_RDONLY);
    ssize_t got = fd < 0 ? -1 : read(fd, at, 63);
    if (fd >= 0) close(fd);
    if (got < 0) return "none";
    at[got] = 0;
    at[strcspn(at, "\n")] = 0;
    return at;
}

static void must(int ret, const char *what)
{
    if (ret) { printf("BAD %s: %s\n", what, strerror(errno)); fflush(stdout); }
}

static void show(bool on)
{
    struct drm_mode_crtc set = { .crtc_id = crtc };
    if (on) {
        set.set_connectors_ptr = (uintptr_t)&connector;
        set.count_connectors = 1;
        set.fb_id = fb[0];
        set.mode = mode;
        set.mode_valid = 1;
    }
    must(ioctl(card, DRM_IOCTL_MODE_SETCRTC, &set), on ? "mode" : "off");
}

/* Flip as fast as the display lets us, as a game does. */
static void *draw(void *o)
{
    static char events[1024];
    int n = 0;
    (void)o;
    while (!stop) {
        struct drm_mode_crtc_page_flip flip = { .crtc_id = crtc, .fb_id = fb[n++ & 1], .flags = DRM_MODE_PAGE_FLIP_EVENT };
        struct pollfd p = { .fd = card, .events = POLLIN };
        pthread_mutex_lock(&lock);
        if (ioctl(card, DRM_IOCTL_MODE_PAGE_FLIP, &flip)) { pthread_mutex_unlock(&lock); usleep(1000); continue; }
        if (poll(&p, 1, 2000) != 1) lost++;
        else if (read(card, events, sizeof events) <= 0) lost++;
        double t = now();
        if (last && t - last > longest) longest = t - last;
        last = t;
        flips++;
        pthread_mutex_unlock(&lock);
    }
    return NULL;
}

/* Is the HDMI PHY's supply, the power chip's ALDO1, switched on? */
static int supply(void)
{
    char path[64];
    for (int i = 0; i < 64; i++) {
        snprintf(path, sizeof path, "/sys/class/regulator/regulator.%d/name", i);
        if (!strcmp(text(path), "aldo1")) {
            snprintf(path, sizeof path, "/sys/class/regulator/regulator.%d/state", i);
            return !strcmp(text(path), "enabled");
        }
    }
    return -1;
}

/* One line that check-tv.py reads. The pace is what a game would feel. */
static void state(const char *when)
{
    int first = flips;
    double start = now();
    usleep(1000000);
    double rate = (flips - first) * 1000 / (now() - start);
    /* Before printf: it reuses the buffers its other arguments point into. */
    int powered = supply();
    printf("STATE %s: flips %.0f lost %d longest %.0f ports %02x tv %d picture %s sound %s connector %s light %d sounds %s%s supply %d pll %08x lcd %08x\n",
           when, rate, lost, longest, peek(PORTS), peek(TV_CTL) >> 31,
           text("/sys/module/bird_tv/parameters/picture"), text("/sys/module/bird_tv/parameters/sound"),
           text("/sys/class/drm/card2-HDMI-A-1/status"), peek(LIGHT) & 0xffff,
           access("/sys/class/sound/card0", F_OK) ? "" : "0", access("/sys/class/sound/card1", F_OK) ? "" : "1", powered,
           peek(PLL_VIDEO0), peek(CLK_LCD));
    fflush(stdout);
    longest = 0;
}

static void until(const char *path, const char *want, int ms)
{
    double end = now() + ms;
    while (strcmp(text(path), want)) {
        if (now() > end) { printf("BAD %s never became %s\n", path, want); fflush(stdout); return; }
        usleep(2000);
    }
}
#define PICTURE "/sys/module/bird_tv/parameters/picture"

static void play(const char *name)
{
    struct snd_pcm_hw_params p;
    char path[64];
    snprintf(path, sizeof path, "/dev/snd/%s", name);
    int fd = open(path, O_RDWR | O_NONBLOCK);
    if (fd < 0) { printf("BAD %s: %s\n", path, strerror(errno)); return; }
    memset(&p, 0, sizeof p);
    p.rmask = ~0u;
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_MASK - SNDRV_PCM_HW_PARAM_FIRST_MASK; i++)
        memset(p.masks[i].bits, 0xff, sizeof p.masks[i].bits);
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_INTERVAL - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL; i++)
        p.intervals[i].max = ~0u;
#define MASK(which, bit) do { struct snd_mask *m = &p.masks[(which) - SNDRV_PCM_HW_PARAM_FIRST_MASK]; \
        memset(m, 0, sizeof *m); m->bits[(bit) >> 5] = 1u << ((bit) & 31); } while (0)
#define VALUE(which, v) do { struct snd_interval *i = &p.intervals[(which) - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL]; \
        i->min = i->max = (v); i->integer = 1; } while (0)
    MASK(SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
    MASK(SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
    VALUE(SNDRV_PCM_HW_PARAM_RATE, 48000);
    VALUE(SNDRV_PCM_HW_PARAM_CHANNELS, 2);
    int ret = ioctl(fd, SNDRV_PCM_IOCTL_HW_PARAMS, &p);
    int err = errno;
    printf("SOUND %s: %s, pll %08x pattern %08x codec %08x hub %08x\n", name, ret ? strerror(err) : "ok",
           peek(PLL_AUDIO), peek(0x03001178), peek(0x03001a50), peek(0x03001a60));
    fflush(stdout);
    close(fd);
}

static void setup(void)
{
    struct drm_mode_card_res res = { 0 };
    uint32_t crtcs[4], connectors[4];
    card = open("/dev/dri/card1", O_RDWR | O_CLOEXEC);
    if (card < 0) { puts("BAD no card1"); return; }
    res.crtc_id_ptr = (uintptr_t)crtcs; res.count_crtcs = 4;
    res.connector_id_ptr = (uintptr_t)connectors; res.count_connectors = 4;
    must(ioctl(card, DRM_IOCTL_MODE_GETRESOURCES, &res), "resources");
    printf("card1 has %d CRTC, %d connector\n", res.count_crtcs, res.count_connectors);
    crtc = crtcs[0]; connector = connectors[0];
    struct drm_mode_modeinfo modes[32];
    struct drm_mode_get_connector get = { .connector_id = connector, .modes_ptr = (uintptr_t)modes, .count_modes = 32 };
    must(ioctl(card, DRM_IOCTL_MODE_GETCONNECTOR, &get), "connector");
    mode = modes[0];
    for (int i = 0; i < 2; i++) {
        struct drm_mode_create_dumb dumb = { .width = mode.hdisplay, .height = mode.vdisplay, .bpp = 32 };
        must(ioctl(card, DRM_IOCTL_MODE_CREATE_DUMB, &dumb), "buffer");
        struct drm_mode_fb_cmd add = { .width = dumb.width, .height = dumb.height, .pitch = dumb.pitch, .bpp = 32, .depth = 24, .handle = dumb.handle };
        must(ioctl(card, DRM_IOCTL_MODE_ADDFB, &add), "frame");
        fb[i] = add.fb_id;
    }
    show(true);
}

int main(void)
{
    static char log[1 << 20], line[128];
    pthread_t thread;
    mkdir("/sys", 0755); mkdir("/dev", 0755); mkdir("/proc", 0755);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    mount("proc", "/proc", "proc", 0, 0);
    int tty = open("/dev/ttyS0", O_RDWR);
    dup2(tty, 1);
    mem = open("/dev/mem", O_RDWR | O_SYNC);
    sleep(1);
    int light = open("/sys/class/backlight/backlight/brightness", O_WRONLY);
    if (light >= 0) { must(write(light, "100", 3) != 3, "light"); close(light); }
    setup();
    if (!access("/still", F_OK)) {
        /* Everything the panel is told by a start and one switch off and on. */
        show(false); usleep(100000); show(true); usleep(300000);
        goto done;
    }
    pthread_create(&thread, NULL, draw, NULL);
    play("pcmC0D0p");
    state("before");
    bool early = !access("/plugged", F_OK);
    if (early) plug(1);
    FILE *list = fopen("/modules", "r");
    while (list && fgets(line, sizeof line, list)) {
        line[strcspn(line, "\n")] = 0;
        int fd = open(line, O_RDONLY);
        double t = now();
        long ret = syscall(SYS_finit_module, fd, "", 0);
        printf("MODULE %s %s %.1f ms\n", line, ret ? strerror(errno) : "ok", now() - t);
        close(fd);
    }
    if (!list) goto end;
    if (early) { until(PICTURE, "connected", 5000); usleep(700000); }
    state(early ? "loaded with a TV" : "loaded");
    if (early) { plug(0); until(PICTURE, "disconnected", 3000); state("unplugged"); goto end; }
    int refused = open("/dev/dri/card2", O_RDWR);
    printf("card2 %s\n", refused < 0 ? "refuses" : "BAD opens");

    plug(1); until(PICTURE, "connected", 3000); usleep(700000);
    state("TV");
    play("pcmC1D0p"); play("pcmC0D0p");
    /* A game that sets the panel's mode again must stay on the TV. */
    pthread_mutex_lock(&lock); show(false); usleep(100000); show(true); last = 0; pthread_mutex_unlock(&lock);
    state("mode set on the TV");
    plug(0); until(PICTURE, "disconnected", 3000);
    state("unplugged");

    plug(1); until(PICTURE, "connected", 3000);
    plug(0); usleep(60000); plug(1); usleep(700000);
    state("a short drop of the plug line");
    plug(3); until(PICTURE, "disconnected", 5000);
    state("TV lets go of the plug line only");
    plug(0); usleep(400000);

    plug(2); until(PICTURE, "connected", 5000); usleep(500000);
    state("TV in standby");
    plug(1); until("/sys/module/bird_tv/parameters/sound", "connected", 6000); usleep(300000);
    state("TV woke");
    plug(0); until(PICTURE, "disconnected", 3000);

    /* With the screen off, then on while the TV has it. */
    pthread_mutex_lock(&lock); show(false); plug(1); until(PICTURE, "connected", 3000);
    show(true); last = 0; pthread_mutex_unlock(&lock);
    state("plugged with the screen off");
    pthread_mutex_lock(&lock); show(false); plug(0); until(PICTURE, "disconnected", 3000);
    show(true); last = 0; pthread_mutex_unlock(&lock);
    state("unplugged with the screen off");

    for (int i = 0; i < 25; i++) {
        plug(1); until(PICTURE, "connected", 3000);
        plug(0); until(PICTURE, "disconnected", 3000);
    }
    state("25 more times");
end:
    stop = 1;
    pthread_join(thread, NULL);
done:;
    int n = klogctl(3, log, sizeof log);
    fwrite(log, 1, n > 0 ? n : 0, stdout);
    puts("\nEND");
    fflush(stdout);
    pause();
}
