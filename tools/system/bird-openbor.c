/* One selected OpenBOR archive, existing per-title settings or shared
 * defaults, and a mapper that cannot outlive this game's scope. */
#define _GNU_SOURCE
#define BIRD_SAVE_RAW
#include "bird-save.h"
#include "bird-openbor.h"
#include <signal.h>
#include <sys/prctl.h>

#ifndef BIRD_BOR_HOME
#define BIRD_BOR_HOME "/storage/openbor"
#define BIRD_BOR_DEFAULT "/usr/config/openbor/master.cfg"
#define BIRD_BOR_MAPPER "/usr/bin/gptokeyb"
#endif

char bird_bor_title[BIRD_BOR_STEM + 1];

static int directory(const char *path)
{
    struct stat st;
    if (!mkdir(path, 0755))
        return 1;
    return errno == EEXIST && !stat(path, &st) && S_ISDIR(st.st_mode);
}

static int settings(void)
{
    struct stat st;
    char title[sizeof(bird_bor_title) + sizeof("Saves/.cfg")];
    if (!directory(BIRD_BOR_HOME) || chdir(BIRD_BOR_HOME) || !directory("Saves"))
        return 0;
    snprintf(title, sizeof(title), "Saves/%s.cfg", bird_bor_title);
    if (!lstat(title, &st))
        return !stat(title, &st) && S_ISREG(st.st_mode);
    if (errno != ENOENT)
        return 0;

    if (lstat("master.cfg", &st)) {
        /* Seed exactly the pinned vendor structure on first use. Never
         * replace an existing settings file or a dangling alias. */
        unsigned char seed[320];
        if (errno != ENOENT)
            return 0;
        FILE *src = fopen(BIRD_BOR_DEFAULT, "rb");
        if (!src)
            return 0;
        int ok = fread(seed, 1, sizeof(seed), src) == sizeof(seed) &&
                 fgetc(src) == EOF && !ferror(src);
        if (fclose(src) || !ok || !bird_save_buffer("master.cfg", seed, sizeof(seed), false))
            return 0;
    } else if (stat("master.cfg", &st) || !S_ISREG(st.st_mode))
        return 0;
    return !symlink("../master.cfg", title);
}

int bird_bor_open(const char *path, char *pack, size_t capacity)
{
    const char *leaf = path ? strrchr(path, '/') : NULL;
    if (!leaf || path[0] != '/')
        return 0;
    ++leaf;
    size_t n = strlen(leaf);
    if (n <= 4 || n - 4 > BIRD_BOR_STEM || strcasecmp(leaf + n - 4, ".pak") ||
        strchr(leaf, '\\') || (n <= 6 && strspn(leaf, ".") >= n - 4))
        return 0;

    /* The decoder seeks independently for each asset. Reopening a proc
     * descriptor gives it its own offset even if the card name changes. */
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 0;
    struct stat st;
    unsigned char header[8];
    int len = snprintf(pack, capacity, "/proc/self/fd/%d", fd);
    if (len < 0 || (size_t)len >= capacity || fstat(fd, &st) || !S_ISREG(st.st_mode) ||
        st.st_size < 12 || pread(fd, header, sizeof(header), 0) != sizeof(header) ||
        memcmp(header, "PACK\0\0\0\0", sizeof(header))) {
        close(fd);
        return 0;
    }
    memcpy(bird_bor_title, leaf, n - 4);
    bird_bor_title[n - 4] = 0;
    if (!settings()) {
        close(fd);
        return 0;
    }
    return 1;
}

int bird_bor_mapper(void)
{
    /* Arm before SDL creates threads. The kernel signals exactly this
     * child even on an abnormal exit, without a PID file or name search. */
    int ready[2];
    if (pipe2(ready, O_CLOEXEC))
        return 0;
    pid_t owner = getpid();
    pid_t child = fork();
    if (!child) {
        close(ready[0]);
        if (!prctl(PR_SET_PDEATHSIG, SIGTERM) && getppid() == owner)
            execl(BIRD_BOR_MAPPER, "gptokeyb", "openbor", (char *)NULL);
        while (write(ready[1], "!", 1) < 0 && errno == EINTR) {}
        _exit(127);
    }
    close(ready[1]);
    /* Successful exec closes the writer. Do not wait for its SDL setup. */
    char failure;
    ssize_t n;
    do {
        n = read(ready[0], &failure, 1);
    } while (n < 0 && errno == EINTR);
    close(ready[0]);
    return child > 0 && n == 0;
}
