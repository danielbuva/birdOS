/* The real bird-mpv-controls loop on a computer: its system calls go to this
 * machine, its paths into a folder, and its clock runs SPEED times faster. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define SPEED 40
static const char *root;

static const char *moved(const char *path) {
    static char text[2][512];
    static int turn;
    const char *name = !strcmp(path, "/dev/input/event4") ? "pad" :
        !strcmp(path, "/dev/input") ? "input" : !strcmp(path, "/run/bird") ? "run" :
        !strcmp(path, "/run/bird/menu-dim") ? "run/menu-dim" :
        !strcmp(path, "/sys/class/backlight/backlight/brightness") ? "light" :
        !strcmp(path, "/storage/bird-data/Bird/state/menu-dim") ? "choice" :
        !strcmp(path, "/storage/bird-data/Bird/state/lid-sound") ? "lid-sound" :
        !strcmp(path, "/run/bird/stay-awake") ? "run/stay-awake" :
        !strcmp(path, "/tmp/mpvsocket") ? "mpv" : NULL;
    if (!name) {
        fprintf(stderr, "unexpected path %s\n", path);
        exit(3);
    }
    turn ^= 1;
    snprintf(text[turn], sizeof(text[turn]), "%s/%s", root, name);
    return text[turn];
}

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    long n = -1;
    (void)a4, (void)a5;
    switch (number) {
    case 26: n = inotify_init1((int)a0); break;
    case 27: n = inotify_add_watch((int)a0, moved((char *)a1), (uint32_t)a2); break;
    case 29: return 96;                       /* no key is held */
    case 101: n = usleep(1000); break;
    case 32: n = flock((int)a0, (int)a1); break;
    case 35: n = unlink(moved((char *)a1)); break;
    case 56: {
        /* AArch64 has another bit for O_NOFOLLOW. */
        int flags = (int)a2 & ~0100000;
        n = open(moved((char *)a1), flags | ((int)a2 & 0100000 ? O_NOFOLLOW : 0), (int)a3);
        break;
    }
    case 57: n = close((int)a0); break;
    case 63: n = read((int)a0, (void *)a1, (size_t)a2); break;
    case 64: n = write((int)a0, (void *)a1, (size_t)a2); break;
    case 73: {
        struct timespec *limit = (void *)a2, short_limit;
        if (limit) {
            long long ns = (limit->tv_sec * 1000000000LL + limit->tv_nsec) / SPEED;
            short_limit = (struct timespec){ ns / 1000000000LL, ns % 1000000000LL };
        }
        n = ppoll((void *)a0, (nfds_t)a1, limit ? &short_limit : NULL, NULL);
        dprintf(2, "wake\n");
        break;
    }
    case 113: {
        struct timespec *t = (void *)a1;
        n = clock_gettime(CLOCK_MONOTONIC, t);
        long long ns = (t->tv_sec % 100000 * 1000000000LL + t->tv_nsec) * SPEED;
        *t = (struct timespec){ ns / 1000000000LL, ns % 1000000000LL };
        break;
    }
    case 198: n = socket((int)a0, (int)a1, (int)a2); break;
    case 203: {
        struct sockaddr_un to = { .sun_family = AF_UNIX };
        snprintf(to.sun_path, sizeof(to.sun_path), "%s", moved(((struct sockaddr_un *)a1)->sun_path));
        n = connect((int)a0, (struct sockaddr *)&to, sizeof(to));
        break;
    }
    case 206: n = send((int)a0, (void *)a1, (size_t)a2, (int)a3); break;
    default: fprintf(stderr, "unexpected call %ld\n", number); exit(3);
    }
    return n < 0 ? -errno : n;
}

/* The freestanding source brings its own names for these. */
#undef POLLIN
#undef POLLOUT
#undef POLLERR
#undef POLLHUP
#undef POLLNVAL
#undef O_NOFOLLOW
#undef IN_MOVED_TO
#undef IN_CREATE
#undef IN_DELETE
#define timespec bird_timespec
#define pollfd bird_pollfd
#define sockaddr_un bird_sockaddr_un
#define BIRD_HOST_TEST 1
#pragma GCC diagnostic ignored "-Wmacro-redefined"
#include "../stock-root/bird-mpv-controls.c"

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    root = argv[1];
    application();
    return 1;
}
