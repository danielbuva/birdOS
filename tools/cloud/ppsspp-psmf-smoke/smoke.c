/* Original headless PSP HLE playback smoke. No PSP firmware is loaded. */
#include <pspkernel.h>
#include <pspiofilemgr.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

PSP_MODULE_INFO("birdos-psmf-smoke", PSP_MODULE_USER, 1, 0);
PSP_MAIN_THREAD_ATTR(PSP_THREAD_ATTR_USER);
enum { STRIDE = 512, HEIGHT = 272, FINISHED = 0x200 };
struct create_args { void *buffer; unsigned bytes; int priority; };
struct start_args { int video_codec, video_stream, audio_codec, audio_stream, mode, speed; };
struct video_args { int stride; void *pixels; unsigned pts; };
extern int scePsmfPlayerCreate(SceUID *, struct create_args *);
extern int scePsmfPlayerSetPsmf(SceUID *, const char *);
extern int scePsmfPlayerStart(SceUID *, struct start_args *, int);
extern int scePsmfPlayerUpdate(SceUID *);
extern int scePsmfPlayerGetVideoData(SceUID *, struct video_args *);
extern int scePsmfPlayerGetCurrentStatus(SceUID *);
extern int scePsmfPlayerDelete(SceUID *);

static unsigned char workspace[3 * 1024 * 1024] __attribute__((aligned(64)));
#ifndef TEST_GAP
#define TEST_GAP 0
#endif
static unsigned pixels[STRIDE * HEIGHT] __attribute__((aligned(64)));

static void emit(const char *line) {
    sceIoDevctl("emulator:", 2, (void *)line, strlen(line), NULL, 0);
}

static int check(const char *step, int result) {
    if (result >= 0) return 1;
    char line[100];
    snprintf(line, sizeof line, "FAIL %s 0x%08x\n", step, (unsigned)result);
    emit(line);
    return 0;
}

int main(void) {
    SceUID player = 0;
    struct create_args create = { workspace, sizeof workspace, 0x17 };
    struct start_args start = { 0x0e, 0, 0x0f, 0, 0, 1 };
    struct video_args video = { STRIDE, pixels, 0 };
    unsigned frames = 0, last = 0;
    int status = 0, fail = 1;
    const char *path = TEST_GAP ? "host0:/original-gap.pmf" : "host0:/original.pmf";
    emit("PSMF smoke start\n");
    if (!check("create", scePsmfPlayerCreate(&player, &create)) ||
        !check("open", scePsmfPlayerSetPsmf(&player, path)) ||
        !check("start", scePsmfPlayerStart(&player, &start, 0)))
        goto end;
    for (unsigned i = 0; i < 400; ++i) {
        status = scePsmfPlayerGetCurrentStatus(&player);
        if (status != 4) break;
        if (!check("update-1", scePsmfPlayerUpdate(&player)) ||
            !check("update-2", scePsmfPlayerUpdate(&player))) goto end;
        if (scePsmfPlayerGetVideoData(&player, &video) == 0) {
            unsigned pixel = pixels[30 * STRIDE + 10];
            unsigned r = pixel & 255, b = (pixel >> 16) & 255;
            int red = r > 160 && b < 60;
            int blue = b > 160 && r < 60;
            // A backend can return the first decoded frame with duration
            // absent. HLE subtracts one nominal frame before reporting PTS.
            unsigned pts = (int32_t)video.pts == -3003 ? 0 : video.pts;
            if (!red && !blue && frames == 0) continue;
            if (frames && pts == last) continue;   // No new decoded frame.
            if (pts != frames * 3003 || (frames < 30 ? !red : !blue)) {
                char line[110];
                snprintf(line, sizeof line, "FAIL frame=%u pts=%u pixel=%08x\n",
                         frames, pts, pixel);
                emit(line);
                goto end;
            }
            last = pts;
            ++frames;
        }
        sceKernelDelayThread(5000);
    }
    {
        char line[100];
        fail = frames != 60 || status != FINISHED;
        snprintf(line, sizeof line, "%s status=%x frames=%u last_pts=%u\n",
                 fail ? "FAIL" : "PASS", status, frames, last);
        emit(line);
    }
end:
    if (player) scePsmfPlayerDelete(&player);
    sceKernelExitGame();
    return fail;
}
