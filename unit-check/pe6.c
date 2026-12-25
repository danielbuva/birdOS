/* Runs launcher/bird-panel.h's own read of PE6 and the screen's ID, and prints both.
 * Goes through the kernel's pin interface, which refuses a pin something else holds. */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
typedef uint32_t u32;
typedef uint64_t u64;
static int same(const char *a, const char *b) { return !strcmp(a, b); }
static long sys_open(const char *p) { int fd = open(p, O_RDONLY | O_CLOEXEC); return fd < 0 ? -errno : fd; }
static long sys_read(long fd, void *b, unsigned long n) { long r = read((int)fd, b, n); return r < 0 ? -errno : r; }
static long sys_close(long fd) { return close((int)fd); }
static long sys_ioctl(long fd, unsigned long what, void *arg) {
    long r = ioctl((int)fd, what, arg);
    if (r < 0) fprintf(stderr, "request %lx: %s\n", what, strerror(errno));
    return r < 0 ? -errno : r;
}
static void pause_ns(long ns) { struct timespec t = { 0, ns }; nanosleep(&t, 0); }
#include "bird-panel.h"
int main(void) {
    int i;
    for (i = 0; i < 3; i++) printf("PE6 with pull-up: %d (1 high, 0 low, -1 not read)\n", pin_high());
    printf("ID is the original's: %d\n", says_original());
    printf("which_panel: %d (0 original, 1 revised, -1 unknown)\n", which_panel());
    return 0;
}
