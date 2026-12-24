/* SPDX-License-Identifier: GPL-2.0-or-later
 * Writes the last 30 seconds of a game as an MP4 (docs/CLIPS.md).
 *
 *   bird-clip-save      0: it is being saved. 1: nothing to save, or no room.
 *                       2: the last one is still being written.
 *
 * It copies the ring and returns. A child does the rest at the lowest
 * priority: the pictures are ready, only the sound is still to be coded. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <time.h>
#include <unistd.h>

#include "bird-clip-ve.h"
#include <stdbool.h>
#include "bird-clip.h"
#include "bird-clip-head.h"

#ifndef CLIP_WATCH
#define CLIP_WATCH "/storage/media/WATCH"
#endif
#define CLIPS CLIP_WATCH "/Clips"
#define PART CLIPS "/.clip-part" /* one name, so a cut leaves one file at most */
#ifndef CLIP_OSD
#define CLIP_OSD "/run/bird/osd-target"
#endif
#ifndef CLIP_GROUP
#define CLIP_GROUP "/sys/fs/cgroup/system.slice/bird-clip.scope"
#endif
#ifndef LIBRARY_INDEX
#define LIBRARY_INDEX "/flash/bird/bird-library-index.py"
#endif
#define CLIP_LOCK CLIP_DIR "/save.lock"
#define KEEP_FREE (16 << 20) /* for saves */
#define SECOND 1000000000LL

static struct clip_ring *clip;

static void say(const char *what)
{
    char target[16] = "", text[64];
    struct sockaddr_in udp = { .sin_family = AF_INET, .sin_port = htons(55355),
                               .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    struct sockaddr_un box = { .sun_family = AF_UNIX };
    int in = open(CLIP_OSD, O_RDONLY | O_CLOEXEC);
    if (in < 0)
        return;
    ssize_t got = read(in, target, sizeof(target) - 1);
    close(in);
    bool kiosk = got > 0 && !strcmp(target, "kiosk\n");
    if (!kiosk && strcmp(target, "retroarch\n"))
        return;
    memcpy(box.sun_path + 1, "bird-kiosk-osd", 14);
    int n = snprintf(text, sizeof(text), kiosk ? "STAY %s\n" : "SHOW_MSG %s", what);
    int fd = socket(kiosk ? AF_UNIX : AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return;
    (void)!sendto(fd, text, n, MSG_DONTWAIT, kiosk ? (void *)&box : (void *)&udp,
                  kiosk ? offsetof(struct sockaddr_un, sun_path) + 15 : sizeof(udp));
    close(fd);
}

/* ---- which part of the ring ---- */

struct cut { uint64_t first, end; int64_t start, stop; };

static bool choose(struct cut *c, uint64_t bytes_after, uint64_t pictures_after)
{
    uint64_t end = atomic_load(&clip->pictures), first = ~0ull;
    int64_t from;
    c->stop = atomic_load(&clip->now);
    if (!end)
        return false;
    int64_t last = clip->picture[(end - 1) % CLIP_PICTURES].at;
    if (c->stop <= last)
        c->stop = last + SECOND / 60;
    from = c->stop - CLIP_SECONDS * SECOND;
    for (uint64_t i = end; i-- > 0;) {
        const struct clip_picture *p = &clip->picture[i % CLIP_PICTURES];
        if (pictures_after - i >= CLIP_PICTURES || bytes_after - p->from > CLIP_VIDEO)
            break;
        if (p->key) {
            first = i;
            if (p->at <= from)
                break;
        }
    }
    if (first == ~0ull)
        return false;
    c->first = first;
    c->end = end;
    /* A picture that stood still for a minute counts from where the clip
     * begins. The ones on the way to it pass in a blink (picture_time). */
    c->start = clip->picture[first % CLIP_PICTURES].at;
    if (c->start < from - SECOND)
        c->start = from - SECOND;
    return true;
}

static int64_t picture_time(const struct cut *c, uint64_t i)
{
    int64_t least = c->start + (int64_t)(i - c->first) * 1000000;
    int64_t at = clip->picture[i % CLIP_PICTURES].at;
    return (at > least ? at : least) - c->start;
}

/* ---- the file ---- */

static bool coded(AVFormatContext *f, AVCodecContext *aac, AVPacket *pkt, AVStream *st)
{
    int r;
    while (!(r = avcodec_receive_packet(aac, pkt))) {
        av_packet_rescale_ts(pkt, aac->time_base, st->time_base);
        pkt->stream_index = st->index;
        if (av_interleaved_write_frame(f, pkt) < 0)
            return false;
    }
    return r == AVERROR(EAGAIN) || r == AVERROR_EOF;
}

static bool write_file(const struct cut *c, const char *name)
{
    const AVCodec *codec = avcodec_find_encoder(AV_CODEC_ID_AAC);
    AVFormatContext *f = NULL;
    AVCodecContext *aac = codec ? avcodec_alloc_context3(codec) : NULL;
    AVPacket *pkt = av_packet_alloc();
    AVFrame *frame = av_frame_alloc();
    AVStream *video, *audio;
    uint8_t *joined = NULL;
    bool ok = false;

    if (!aac || !pkt || !frame || avformat_alloc_output_context2(&f, NULL, "mp4", name) < 0)
        return false;
    video = avformat_new_stream(f, NULL);
    audio = avformat_new_stream(f, NULL);
    if (!video || !audio)
        return false;
    video->time_base = (AVRational){ 1, 90000 };
    video->codecpar->codec_type = AVMEDIA_TYPE_VIDEO;
    video->codecpar->codec_id = AV_CODEC_ID_H264;
    video->codecpar->width = clip->width;
    video->codecpar->height = clip->height;
    video->codecpar->extradata = av_mallocz(128 + AV_INPUT_BUFFER_PADDING_SIZE);
    video->codecpar->extradata_size = headers(video->codecpar->extradata, clip->width, clip->height);

    aac->sample_rate = CLIP_RATE;
    aac->sample_fmt = AV_SAMPLE_FMT_FLTP;
    aac->bit_rate = 160000;
    aac->time_base = (AVRational){ 1, CLIP_RATE };
    aac->flags |= AV_CODEC_FLAG_GLOBAL_HEADER;
    aac->thread_count = 1;
    av_channel_layout_default(&aac->ch_layout, 2);
    if (avcodec_open2(aac, codec, NULL) < 0 ||
        avcodec_parameters_from_context(audio->codecpar, aac) < 0 ||
        avio_open(&f->pb, name, AVIO_FLAG_WRITE) < 0 ||
        avformat_write_header(f, NULL) < 0)
        return false;
    frame->nb_samples = aac->frame_size;
    frame->format = aac->sample_fmt;
    frame->sample_rate = CLIP_RATE;
    av_channel_layout_copy(&frame->ch_layout, &aac->ch_layout);
    if (av_frame_get_buffer(frame, 0) < 0)
        return false;

    int64_t sample = c->start / 1000 * CLIP_RATE / 1000000, begun = sample;
    int64_t samples_end = c->stop / 1000 * CLIP_RATE / 1000000, heard = atomic_load(&clip->sound);
    uint64_t i = c->first;
    while (i < c->end || sample < samples_end) {
        if (i < c->end && (sample >= samples_end ||
                           picture_time(c, i) <= (sample - begun) * SECOND / CLIP_RATE)) {
            const struct clip_picture *p = &clip->picture[i % CLIP_PICTURES];
            int64_t next = i + 1 < c->end ? picture_time(c, i + 1) : c->stop - c->start;
            uint32_t place = p->from % CLIP_VIDEO;
            av_packet_unref(pkt);
            pkt->data = clip->video + place;
            pkt->size = p->size;
            if (place + p->size > CLIP_VIDEO) {
                uint32_t part = CLIP_VIDEO - place;
                if (!(joined = av_malloc(p->size)))
                    goto out;
                memcpy(joined, clip->video + place, part);
                memcpy(joined + part, clip->video, p->size - part);
                pkt->data = joined;
            }
            pkt->stream_index = video->index;
            pkt->flags = p->key ? AV_PKT_FLAG_KEY : 0;
            pkt->pts = pkt->dts = av_rescale(picture_time(c, i), video->time_base.den, SECOND);
            pkt->duration = av_rescale(next, video->time_base.den, SECOND) - pkt->pts;
            if (av_interleaved_write_frame(f, pkt) < 0)
                goto out;
            av_freep(&joined);
            i++;
            continue;
        }
        if (av_frame_make_writable(frame) < 0)
            goto out;
        for (int n = 0; n < frame->nb_samples; n++) {
            /* What was never written, or is older than the ring, is silence. */
            int64_t at = sample + n;
            bool there = at < heard && at >= 0 && heard - at <= CLIP_SOUND;
            for (int side = 0; side < 2; side++)
                ((float *)frame->data[side])[n] = there ? clip->sample[at % CLIP_SOUND][side] / 32768.f : 0;
        }
        frame->pts = sample - begun;
        sample += frame->nb_samples;
        if (avcodec_send_frame(aac, frame) < 0 || !coded(f, aac, pkt, audio))
            goto out;
    }
    if (avcodec_send_frame(aac, NULL) < 0 || !coded(f, aac, pkt, audio))
        goto out;
    ok = av_write_trailer(f) >= 0;
out:
    av_free(joined);
    return avio_closep(&f->pb) >= 0 && ok;
}

/* The game's name and the time, in letters that every card takes. */
static void file_name(char *out, size_t size)
{
    const char *base = strrchr(clip->path, '/');
    char name[128], when[32];
    time_t now = time(NULL);
    struct tm tm;
    base = base ? base + 1 : clip->path;
    const char *dot = strrchr(base, '.');
    size_t n = dot && dot != base ? (size_t)(dot - base) : strlen(base);
    if (n > 100)
        for (n = 100; n && (base[n] & 0xc0) == 0x80; n--)
            ;
    memcpy(name, base, n);
    name[n] = 0;
    for (char *c = name; *c; c++)
        if ((unsigned char)*c < 32 || strchr("\"*/:<>?\\|", *c))
            *c = '_';
    localtime_r(&now, &tm);
    strftime(when, sizeof(when), "%Y-%m-%d %H.%M.%S", &tm);
    snprintf(out, size, CLIPS "/%s %s.mp4", *name ? name : "Clip", when);
}

static bool settle(const char *path, int flags)
{
    int fd = open(path, flags | O_CLOEXEC);
    bool ok = fd >= 0 && !fsync(fd);
    if (fd >= 0)
        close(fd);
    return ok;
}

#ifndef CLIP_STAY
/* The in-game menu starts this from inside the game's group, which has to be
 * empty before the menu comes back: a group of its own, or the way out of the
 * game waits for the clip, or ends it. */
static void leave_game(void)
{
    mkdir(CLIP_GROUP, 0755);
    int fd = open(CLIP_GROUP "/cgroup.procs", O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, "0", 1) != 1)
        fprintf(stderr, "bird-clip-save: no group of its own\n");
    if (fd >= 0)
        close(fd);
}
#endif

/* Watch gets it. The supervisor looks for the word as a game ends, after the
 * game's owner has removed CLIP_OSD. When that is over already this does it. */
static void list_clip(void)
{
    close(open(CLIP_SAVED, O_WRONLY | O_CREAT | O_CLOEXEC, 0600));
#ifndef CLIP_STAY
    if (access(CLIP_OSD, F_OK) && access("/storage/bird-data/Bird/dev/no-library-index", F_OK) &&
        !unlink(CLIP_SAVED))
        execl("/usr/bin/python3", "python3", LIBRARY_INDEX, "--pause-while",
              "/run/bird/content-runner-*.state", "/storage/bird-data", (char *)NULL);
#endif
}

int main(void)
{
    char name[512];
    struct cut c;
    struct statvfs room;
    int fd = open(CLIP_RING, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return 1;
    /* Held until the child is through, so a second press can't make two, nor one
     * in the next game, whose ring is another file. */
    int lock = open(CLIP_LOCK, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB))
        return 2;
    const struct clip_ring *ring = mmap(NULL, sizeof(*ring), PROT_READ, MAP_SHARED, fd, 0);
    clip = mmap(NULL, sizeof(*clip), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (ring == MAP_FAILED || clip == MAP_FAILED || ring->magic != CLIP_MAGIC)
        return 1;
    /* The counters first: they say less than what is there. */
    memcpy(clip, ring, offsetof(struct clip_ring, picture));
    atomic_thread_fence(memory_order_seq_cst);
    memcpy(clip->picture, ring->picture, sizeof(*ring) - offsetof(struct clip_ring, picture));
    atomic_thread_fence(memory_order_seq_cst);
    if (!choose(&c, atomic_load(&((struct clip_ring *)ring)->bytes),
                atomic_load(&((struct clip_ring *)ring)->pictures)))
        return 1;
    mkdir(CLIP_WATCH, 0755);
    mkdir(CLIPS, 0755);
    if (statvfs(CLIPS, &room) || (uint64_t)room.f_bavail * room.f_frsize < KEEP_FREE + CLIP_VIDEO) {
        say("NO ROOM FOR A CLIP");
        return 1;
    }
    file_name(name, sizeof(name));
    say("SAVING CLIP");
#ifndef CLIP_STAY
    pid_t pid = fork();
    if (pid)
        return pid < 0;
    setsid();
    leave_game();
#endif
    setpriority(PRIO_PROCESS, 0, 19);
    sched_setscheduler(0, SCHED_IDLE, &(struct sched_param){0});
    syscall(SYS_ioprio_set, 1, 0, 3 << 13); /* the card only when nobody wants it */
    /* A name that is there is a whole file: written, on the card, then named. */
    if (write_file(&c, PART) && settle(PART, O_RDWR) && !rename(PART, name) &&
        settle(CLIPS, O_RDONLY | O_DIRECTORY)) {
        say("CLIP SAVED");
        list_clip();
        return 0;
    }
    unlink(PART);
    say("CLIP NOT SAVED");
    return 1;
}
