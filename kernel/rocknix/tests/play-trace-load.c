/* Known work for checking play-trace: a spinner, a thread that wakes every
 * 5 ms and works 1 ms, two that hand a byte back and forth, and with a DRM
 * card a client that shows a new picture every refresh and holds every
 * tenth for two. Runs until its standard input closes. Arguments: the card,
 * or nothing. */
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <time.h>
#include <unistd.h>

static volatile int stop;
static int ping[2], pong[2];

static uint64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}

static void *spinner(void *arg)
{
    prctl(PR_SET_NAME, "load-spin");
    while (!stop)
        ;
    return arg;
}

static void *beat(void *arg)
{
    prctl(PR_SET_NAME, "load-beat");
    for (uint64_t next = now(); !stop;) {
        next += 5000000;
        struct timespec t = { (time_t)(next / 1000000000u), (long)(next % 1000000000u) };
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
        for (uint64_t end = now() + 1000000; now() < end;)
            ;
    }
    return arg;
}

static void *left(void *arg)
{
    char c = 'x';
    prctl(PR_SET_NAME, "load-left");
    while (!stop) {
        usleep(2000);
        if (write(ping[1], &c, 1) != 1 || read(pong[0], &c, 1) != 1)
            break;
    }
    return arg;
}

static void *right(void *arg)
{
    char c;
    prctl(PR_SET_NAME, "load-right");
    while (read(ping[0], &c, 1) == 1 && write(pong[1], &c, 1) == 1)
        ;
    return arg;
}

static void *pictures(void *arg)
{
    int fd = open(arg, O_RDWR | O_CLOEXEC);
    uint32_t crtc[4], connector[4], fb[2];
    struct drm_mode_card_res r = { .crtc_id_ptr = (uintptr_t)crtc, .count_crtcs = 4,
        .connector_id_ptr = (uintptr_t)connector, .count_connectors = 4 };
    struct drm_mode_modeinfo modes[64];
    struct drm_mode_get_connector c = { .modes_ptr = (uintptr_t)modes, .count_modes = 64 };
    prctl(PR_SET_NAME, "load-pictures");
    if (fd < 0 || ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &r) || !r.count_crtcs || !r.count_connectors)
        goto fail;
    /* The first question only fills in how many modes there are. */
    struct drm_mode_get_connector count = { .connector_id = c.connector_id = connector[0] };
    if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &count) || count.count_modes > 64 ||
        ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c) || !c.count_modes)
        goto fail;
    for (int i = 0; i < 2; i++) {
        struct drm_mode_create_dumb d = { .width = modes[0].hdisplay, .height = modes[0].vdisplay, .bpp = 32 };
        if (ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &d))
            goto fail;
        struct drm_mode_fb_cmd f = { .width = d.width, .height = d.height, .pitch = d.pitch,
            .bpp = 32, .depth = 24, .handle = d.handle };
        if (ioctl(fd, DRM_IOCTL_MODE_ADDFB, &f))
            goto fail;
        fb[i] = f.fb_id;
    }
    struct drm_mode_crtc s = { .set_connectors_ptr = (uintptr_t)connector, .count_connectors = 1,
        .crtc_id = crtc[0], .fb_id = fb[0], .mode_valid = 1, .mode = modes[0] };
    if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &s))
        goto fail;
    for (unsigned n = 1; !stop; n++) {
        char event[256];
        struct drm_mode_crtc_page_flip f = { .crtc_id = crtc[0], .fb_id = fb[n % 2],
            .flags = DRM_MODE_PAGE_FLIP_EVENT };
        if (n % 10 == 0) {
            union drm_wait_vblank v = { .request = { .type = _DRM_VBLANK_RELATIVE, .sequence = 1 } };
            ioctl(fd, DRM_IOCTL_WAIT_VBLANK, &v);
        }
        usleep(4000); /* a game's work */
        if (ioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &f) || read(fd, event, sizeof(event)) <= 0)
            goto fail;
    }
    return arg;
fail:
    fprintf(stderr, "load: no pictures\n");
    return NULL;
}

int main(int argc, char **argv)
{
    pthread_t t;
    char c;
    if (pipe(ping) || pipe(pong))
        return 1;
    pthread_create(&t, NULL, spinner, NULL);
    pthread_create(&t, NULL, beat, NULL);
    pthread_create(&t, NULL, left, NULL);
    pthread_create(&t, NULL, right, NULL);
    if (argc > 1)
        pthread_create(&t, NULL, pictures, argv[1]);
    puts("ready");
    fflush(stdout);
    while (read(0, &c, 1) > 0)
        ;
    stop = 1;
    return 0;
}
