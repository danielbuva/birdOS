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
    for (unsigned i = 0; i < 3; ++i) {
        struct buffer fb = {17 + i};
        bool waiting = true;
        queue(&fb);
        assert(commits == (int)i + 1 && lab_buffer == fb.fb_id);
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
