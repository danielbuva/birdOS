/* LD_PRELOAD for test-bird-bluetooth.py: Tools > Bluetooth on a host. The
 * panel is the file $FAKE_FB and the built-in pad is the FIFO $FAKE_PAD,
 * which answers the device contract's name and IDs as event4. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include "bird-device-contract.h"

static int pad = -1;

int open(const char *path, int flags, ...)
{
    static int (*real)(const char *, int, ...);
    va_list ap;
    va_start(ap, flags);
    int mode = va_arg(ap, int);
    va_end(ap);
    if (!real)
        real = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open");
    if (!strcmp(path, BIRD_DEVICE_FRAMEBUFFER_NODE))
        return real(getenv("FAKE_FB"), O_RDWR);
    if (!strcmp(path, "/dev/input/event4"))
        return pad = real(getenv("FAKE_PAD"), O_RDONLY | O_NONBLOCK);
    if (!strncmp(path, "/dev/input/event", 16))
        return -1;
    return real(path, flags, mode);
}

int ioctl(int fd, unsigned long request, ...)
{
    static int (*real)(int, unsigned long, ...);
    va_list ap;
    va_start(ap, request);
    void *arg = va_arg(ap, void *);
    va_end(ap);
    if (!real)
        real = (int (*)(int, unsigned long, ...))dlsym(RTLD_NEXT, "ioctl");
    if (fd == pad && _IOC_TYPE(request) == 'E' && _IOC_NR(request) == 0x06) {
        strcpy(arg, BIRD_DEVICE_INPUT_NAME);
        return (int)strlen(BIRD_DEVICE_INPUT_NAME);
    }
    if (fd == pad && request == EVIOCGID) {
        struct input_id id = { BIRD_DEVICE_INPUT_BUS, BIRD_DEVICE_INPUT_VENDOR,
                               BIRD_DEVICE_INPUT_PRODUCT, BIRD_DEVICE_INPUT_VERSION };
        memcpy(arg, &id, sizeof(id));
        return 0;
    }
    return real(fd, request, arg);
}
