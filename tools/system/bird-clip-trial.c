/* SPDX-License-Identifier: GPL-2.0-or-later
 * Finds how the H700's encoder wants to be told that a picture is RGB
 * (docs/CLIPS.md, C1). Not part of a build: a trial on a unit runs it once.
 *
 * Paints blocks of known colours into a buffer the display could show, has them
 * encoded with every value of the input unit's format field and three ways to
 * count the stride, decodes the result and says which one looks right:
 *
 *   control stride  error   matrix
 *
 * error is the mean distance a sample, 0 to 255. Right is below 3. The best
 * line's first two words are what /run/bird/clip-isp takes. */
#include <libavcodec/avcodec.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>

#include "bird-clip-head.h"
#include "bird-screen.h"

#define WIDTH 640
#define HEIGHT 480
#define STRIDE (WIDTH * 4)
#define ROOM (512 * 1024)

/* Eight strong colours and eight greys, so no swap of channels looks right. */
static uint32_t colour(int x, int y)
{
    static const uint32_t strong[8] = { 0xe02020, 0x20c040, 0x2030e0, 0xe0d020,
                                        0xd030c0, 0x20c0d0, 0xf08010, 0x603090 };
    int n = x / 80;
    return y / 60 % 2 ? 0x10101 * (unsigned)(16 + n * 30) : strong[(n + y / 120) % 8];
}

static const struct { const char *name; double r, b; bool full; } matrix[] = {
    { "BT.601", .299, .114, false }, { "BT.601 full", .299, .114, true },
    { "BT.709", .2126, .0722, false }, { "BT.709 full", .2126, .0722, true } };

static void expected(int m, uint32_t rgb, double out[3])
{
    double r = (rgb >> 16 & 255) / 255., g = (rgb >> 8 & 255) / 255., b = (rgb & 255) / 255.;
    double y = matrix[m].r * r + (1 - matrix[m].r - matrix[m].b) * g + matrix[m].b * b;
    double u = (b - y) / 2 / (1 - matrix[m].b), v = (r - y) / 2 / (1 - matrix[m].r);
    out[0] = matrix[m].full ? y * 255 : 16 + y * 219;
    out[1] = 128 + u * (matrix[m].full ? 255 : 224);
    out[2] = 128 + v * (matrix[m].full ? 255 : 224);
}

/* Mean error in the middle of each block, where no filter reaches. */
static double distance(const AVFrame *f, int m)
{
    double sum = 0;
    int n = 0;
    for (int y = 20; y < HEIGHT; y += 60)
        for (int x = 40; x < WIDTH; x += 80) {
            double want[3];
            expected(m, colour(x, y), want);
            sum += abs(f->data[0][y * f->linesize[0] + x] - (int)(want[0] + .5));
            sum += abs(f->data[1][y / 2 * f->linesize[1] + x / 2] - (int)(want[1] + .5));
            sum += abs(f->data[2][y / 2 * f->linesize[2] + x / 2] - (int)(want[2] + .5));
            n += 3;
        }
    return sum / n;
}

static double judge(uint8_t *coded, uint32_t size, int *best)
{
    AVCodecContext *c = avcodec_alloc_context3(avcodec_find_decoder(AV_CODEC_ID_H264));
    AVPacket *pkt = av_packet_alloc();
    AVFrame *f = av_frame_alloc();
    double least = 256;
    c->extradata = av_mallocz(128 + AV_INPUT_BUFFER_PADDING_SIZE);
    c->extradata_size = headers(c->extradata, WIDTH, HEIGHT);
    uint32_t unit = size - 4;
    for (int i = 0; i < 4; i++)
        coded[i] = unit >> (24 - 8 * i);
    if (!avcodec_open2(c, NULL, NULL) && !av_new_packet(pkt, size)) {
        memcpy(pkt->data, coded, size);
        if (!avcodec_send_packet(c, pkt) && !avcodec_send_packet(c, NULL) &&
            !avcodec_receive_frame(c, f) && f->width == WIDTH && f->height == HEIGHT)
            for (int m = 0; m < 4; m++) {
                double d = distance(f, m);
                if (d < least) {
                    least = d;
                    *best = m;
                }
            }
    }
    av_frame_free(&f);
    av_packet_free(&pkt);
    avcodec_free_context(&c);
    return least;
}

#ifndef TRIAL_ENCODE
static uint32_t *paint(int *memory)
{
    /* Twice as high as needed: a stride counted wrong reads on. */
    struct drm_mode_create_dumb d = { .width = WIDTH, .height = HEIGHT * 4, .bpp = 32 };
    struct drm_mode_map_dumb map = {0};
    struct drm_prime_handle share = { .flags = DRM_CLOEXEC | O_RDWR };
    struct screen s;
    if (!screen_open(&s) || screen_ask(s.card, DRM_IOCTL_MODE_CREATE_DUMB, &d) || d.pitch != STRIDE)
        return NULL;
    map.handle = share.handle = d.handle;
    if (screen_ask(s.card, DRM_IOCTL_MODE_MAP_DUMB, &map) ||
        screen_ask(s.card, DRM_IOCTL_PRIME_HANDLE_TO_FD, &share))
        return NULL;
    *memory = share.fd;
    void *at = mmap(NULL, d.size, PROT_READ | PROT_WRITE, MAP_SHARED, s.card, map.offset);
    return at == MAP_FAILED ? NULL : at;
}
#define TRIAL_ENCODE(clip, job) screen_ask(clip, BIRD_CLIP_PICTURE, job)
#endif

int main(void)
{
    static uint8_t coded[ROOM];
    struct bird_clip_size size = { WIDTH, HEIGHT };
    int memory = -1, clip = open("/dev/bird-clip", O_RDWR | O_CLOEXEC);
    uint32_t *picture = paint(&memory), control = 0, stride = 0;
    double least = 256;
    int looks = 0;
    if (!picture || clip < 0 || screen_ask(clip, BIRD_CLIP_SIZE, &size)) {
        perror("bird-clip-trial");
        return 1;
    }
    for (int y = 0; y < HEIGHT * 4; y++)
        for (int x = 0; x < WIDTH; x++)
            picture[y * WIDTH + x] = y < HEIGHT ? colour(x, y) : 0;
    av_log_set_level(AV_LOG_QUIET);
    for (uint32_t code = 0; code < 32; code++)
        for (uint32_t unit = 0; unit < 3; unit++) {
            const uint32_t strides[] = { STRIDE / 16, WIDTH / 16, WIDTH };
            struct bird_clip_picture job = { .out = (uintptr_t)coded, .room = ROOM, .fd = memory,
                .stride = STRIDE, .format = BIRD_CLIP_XRGB, .qp = 20, .idr = 1,
                /* The driver takes 0 for "yours", so code 0 carries a bit nobody reads. */
                .isp = code ? code << 27 : 1, .isp_stride = strides[unit] };
            int m = 0;
            if (TRIAL_ENCODE(clip, &job)) {
                printf("0x%08x %3u  %s\n", job.isp, job.isp_stride, strerror(errno));
                continue;
            }
            double d = judge(coded, job.size, &m);
            printf("0x%08x %3u  %5.1f   %s   %u bytes %u us\n", job.isp, job.isp_stride, d,
                   matrix[m].name, job.size, job.usec);
            if (d < least) {
                least = d;
                looks = m;
                control = job.isp;
                stride = job.isp_stride;
            }
        }
    printf("best: 0x%08x %u  %.1f %s%s\n", control, stride, least, matrix[looks].name,
           least < 3 ? "" : "  NOT RIGHT, no format fits");
    return least >= 3;
}
