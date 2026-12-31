/* SPDX-License-Identifier: GPL-2.0-or-later
 * Isolated Linux test only. Run the actual KMS, Mesa and PipeWire paths with
 * frame-unit.c's pad, Panfrost's null GPU, a simulated panel and sound clock.
 * Put record.so first, then this library, then the Mesa stand-in. */
#define drmModeGetConnector lab_connector
#define drmModePageFlip lab_flip
#define drmHandleEvent lab_handle
#define pw_thread_loop_wait lab_wait
#define pw_thread_loop_lock lab_lock
#define pw_properties_setf lab_properties_setf
#define ioctl lab_ioctl
#include "../frame-unit.c"
#undef drmModeGetConnector
#undef drmModePageFlip
#undef drmHandleEvent
#undef pw_thread_loop_wait
#undef pw_thread_loop_lock
#undef pw_properties_setf
#undef ioctl
#include <errno.h>
#include <fcntl.h>
#include <linux/dma-buf.h>
#include <linux/sync_file.h>
#include <time.h>
#include <unistd.h>

#ifndef DMA_BUF_IOCTL_EXPORT_SYNC_FILE
struct dma_buf_export_sync_file { __u32 flags; __s32 fd; };
#define DMA_BUF_IOCTL_EXPORT_SYNC_FILE _IOWR(DMA_BUF_BASE, 2, struct dma_buf_export_sync_file)
#endif

static int64_t panel, audio, ready;
static const int64_t period = 813 * 533 * 1000000LL / 26000;
static int64_t take = 512 * 1000000000LL / 48000;

/* frame-unit.c supplies up to 512 stereo frames. As in the replay, use the
 * power of two below the request at 48 kHz, with no other active stream. */
int pw_properties_setf(struct pw_properties *p, const char *key, const char *fmt, ...)
{
    (void)p;
    if (!strcmp(key, PW_KEY_NODE_LATENCY)) {
        if (strcmp(fmt, "%u/%u"))
            abort();
        va_list args;
        va_start(args, fmt);
        unsigned frames = va_arg(args, unsigned);
        unsigned rate = va_arg(args, unsigned);
        va_end(args);
        if (rate != 48000 || frames < 128 || frames >= 1024)
            abort();
        unsigned quantum = frames >= 512 ? 512 : frames >= 256 ? 256 : 128;
        stream.lent.requested = quantum;
        take = quantum * 1000000000LL / rate;
    }
    return 1;
}

static int64_t ns(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return now.tv_sec * 1000000000LL + now.tv_nsec;
}

static void until(int64_t when)
{
    struct timespec t = {when / 1000000000, when % 1000000000};
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == EINTR) {}
}

drmModeConnectorPtr drmModeGetConnector(int fd, uint32_t id_number)
{
    drmModeConnectorPtr c = lab_connector(fd, id_number);
    c->connector_type = getenv("BIRD_TEST_TV") ? DRM_MODE_CONNECTOR_HDMIA : DRM_MODE_CONNECTOR_DSI;
    return c;
}

int drmModePageFlip(int fd, uint32_t crtc, uint32_t buffer, uint32_t flags, void *data)
{
    ready = ns();
    panel = (ready / period + 1) * period;
    return lab_flip(fd, crtc, buffer, flags, data);
}

int drmHandleEvent(int fd, drmEventContextPtr context)
{
    if (waiting && context->page_flip_handler) {
        until(panel);
        context->page_flip_handler(fd, panel / period, panel / 1000000000, panel % 1000000000 / 1000, waiting);
        waiting = NULL;
    }
    return 0;
}

/* Mesa's null GPU produces no fence. It has already finished. */
int drmPrimeHandleToFD(int fd, uint32_t handle, uint32_t flags, int *out)
{
    (void)fd; (void)handle; (void)flags;
    *out = open("/dev/null", O_RDONLY | O_CLOEXEC);
    return *out < 0 ? -1 : 0;
}

int ioctl(int fd, unsigned long request, ...)
{
    va_list args;
    va_start(args, request);
    void *data = va_arg(args, void *);
    va_end(args);
    if (request == DMA_BUF_IOCTL_EXPORT_SYNC_FILE) {
        struct dma_buf_export_sync_file *out = data;
        if (getenv("BIRD_TEST_NO_FENCE"))
            return -1;
        out->fd = fcntl(fd, F_DUPFD_CLOEXEC, 3);
        return out->fd < 0 ? -1 : 0;
    }
    if (request == SYNC_IOC_FILE_INFO) {
        struct sync_file_info *info = data;
        struct sync_fence_info *job = (void *)(uintptr_t)info->sync_fence_info;
        if (info->num_fences < 1 || !job)
            return -1;
        info->num_fences = 1;
        job->status = 1;
        job->timestamp_ns = 1;
        return 0;
    }
    return lab_ioctl(fd, request, data);
}

/* Process all cycles due when the writer enters, including on a long
 * frame. On a full ring, let the next take unblock the real writer. */
void pw_thread_loop_lock(struct pw_thread_loop *l)
{
    if (!stream.events || stream.state != PW_STREAM_STATE_STREAMING) {
        audio = 0;
        return;
    }
    int64_t now = ns();
    if (!audio)
        audio = now + take;
    while (audio <= now) {
        audio += take;
        lab_wait(l);
    }
}

void pw_thread_loop_wait(struct pw_thread_loop *l)
{
    if (audio) {
        until(audio);
        audio += take;
    }
    lab_wait(l);
}

/* bird-udev.h selects the pad from /run/udev/data/c13:68. */
struct udev_device *udev_device_new_from_devnum(struct udev *u, char type, dev_t dev)
{
    return type == 'c' && dev == makedev(13, 68) ? udev_device_new_from_syspath(u, "pad") : NULL;
}
