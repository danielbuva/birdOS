// SPDX-License-Identifier: GPL-2.0-or-later
/* A program that hands jobs to a pretend chip, for test-gpu-frame.py: five pictures of three jobs of geometry,
 * two of pixels and one wait each. "flip" ends a picture with a page flip, "swap LIB" with the eglSwapBuffers
 * that it asks LIB for by name, as SDL does. */
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>

int main(int argc, char **argv)
{
    int fd = open("/dev/null", O_RDWR);
    unsigned (*swap)(void *, void *) = 0;
    if (argc > 2) swap = (unsigned (*)(void *, void *))dlsym(dlopen(argv[2], RTLD_NOW), "eglSwapBuffers");
    if (argc > 2 && !swap) return 3;
    for (int picture = 0; picture < 6; picture++) {
        for (int job = 0; job < 5; job++) {
            uint32_t submit[10] = { 0 };
            submit[9] = job >= 3;                                /* requirements: a job of pixels */
            ioctl(fd, _IOW('d', 0x40, submit), submit);
        }
        uint32_t wait[4] = { 0 };
        ioctl(fd, _IOW('d', 0x41, wait), wait);
        if (swap) { if (swap(0, 0) != 7) return 4; }
        else ioctl(fd, _IOWR('d', 0xb0, wait), wait);
    }
    return 0;
}
