/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

static int commits;
static unsigned g_drm_fd, g_crtc_id;

static int drmModePageFlip(int fd, int crtc, unsigned id, int flags)
{
    assert(fd == 0 && crtc == 0 && id && flags == 1);
    commits++;
    return 0;
}

#include "gfx/drivers_context/drm_ctx.c"

#ifdef TEST_RESUME
struct gl3_filter_chain_texture { bool used; };
struct video { uint64_t frame_count; };
static struct video state;
static struct video *video_state_get_ptr(void) { return &state; }
enum { BIRD_RESUME_IDLE, REFUSED };
static int bird_resume;
static void bird_resume_apply(void) {}
#include "runloop.c"
#include "gfx/video_driver.c"
#include "gfx/drivers/gl3.c"

static void warmup(int fd)
{
    struct buffer fb = { 11 };
    bool waiting = true;
    bird_resume = REFUSED;
    apply();
    video_driver_frame(&fb, 1, 1, 2);
    draw(0);
    assert(!lab_drawing_restored);
    bird_resume = BIRD_RESUME_IDLE;
    apply();
    state.frame_count = 2;
    video_driver_frame(NULL, 1, 1, 2);
    draw(2);
    assert(!lab_drawing_restored);
    state.frame_count = 3;
    video_driver_frame(&fb, 1, 1, 2);
    draw(1);
    queue(&fb);
    assert(!lab_queued_restored);
    draw(3);
    assert(lab_drawing_restored);
    drm_flip_handler(0, 22, 0, 0, &waiting);
    assert(!waiting && !lab_queued_restored);
    if (fd >= 0) {
        uint32_t report[4];
        assert(read(fd, report, sizeof(report)) == -1 && errno == EAGAIN);
    }
    commits = 0;
}
#endif

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *name = "report";
    int fd = -1;
    if (argv[1][0] == 'p') {
        assert(!mkfifo(name, 0600));
        fd = open(name, O_RDWR | O_NONBLOCK);
    } else if (argv[1][0] == 'f')
        fd = open(name, O_CREAT | O_EXCL | O_RDWR, 0600);
    else
        assert(!symlink("target", name));
#ifdef TEST_RESUME
    warmup(argv[1][0] == 'p' ? fd : -1);
#endif
    for (unsigned i = 0; i < 3; ++i) {
        struct buffer fb = {17 + i};
        bool waiting = true;
        queue(&fb);
        assert(commits == (int)i + 1 && lab_buffer == fb.fb_id);
#ifdef TEST_RESUME
        draw(1);
        assert(lab_queued_restored);
        draw(4 + i);
#endif
        errno = EDOM;
        drm_flip_handler(0, 100 + i, 4, 200 + i, &waiting);
        assert(!waiting && errno == EDOM);
        if (argv[1][0] == 'p') {
            uint32_t msg[4];
            assert(read(fd, msg, sizeof(msg)) == sizeof(msg));
            assert(msg[0] == 100 + i && msg[1] == 4 && msg[2] == 200 + i && msg[3] == 17 + i);
        } else if (argv[1][0] == 'f')
            assert(lseek(fd, 0, SEEK_END) == 0);
        else
            assert(access("target", F_OK) != 0);
    }
    if (fd != -1)
        close(fd);
    assert(!unlink(name));
    return 0;
}
