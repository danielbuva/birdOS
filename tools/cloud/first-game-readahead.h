/* Read only the already selected SYSTEM, yielding at the next chunk to content. */
#ifndef BIRD_READAHEAD_H
#define BIRD_READAHEAD_H
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/stat.h>
#include <unistd.h>

#define BIRD_PREFETCH_CHUNK (128U * 1024U)
#define BIRD_PREFETCH_LIMIT (20U * 1024U * 1024U)
enum bird_prefetch_result { PREFETCH_COMPLETE, PREFETCH_CANCELLED, PREFETCH_UNAVAILABLE };

static bool prefetch_marker(const char *name)
{
    size_t n = strlen(name);
    return !strcmp(name, "bird-launch-request") || !strcmp(name, "bird-launch-action") ||
           !strcmp(name, "content-session.pid") ||
           (n > 21 && !strncmp(name, "content-runner-", 15) && !strcmp(name + n - 6, ".state"));
}

static bool prefetch_active(const char *run)
{
    DIR *d = opendir(run);
    if (!d)
        return true;
    bool active = false;
    errno = 0;
    for (struct dirent *e; (e = readdir(d));)
        if (prefetch_marker(e->d_name)) { active = true; break; }
    active |= errno != 0;
    closedir(d);
    return active;
}

static bool prefetch_event(int fd)
{
    union { struct inotify_event align; char buf[4096]; } events;
    /* Never spin through an unbounded stream of unrelated runtime events. */
    for (unsigned batch = 0; batch < 4; batch++) {
        ssize_t n = read(fd, events.buf, sizeof events.buf);
        if (n < 0 && errno == EAGAIN)
            return false;
        if (n <= 0)
            return true;
        for (size_t at = 0; at < (size_t)n;) {
            struct inotify_event *e = (void *)(events.buf + at);
            if ((e->mask & (IN_Q_OVERFLOW | IN_IGNORED | IN_DELETE_SELF | IN_MOVE_SELF)) ||
                (e->len && prefetch_marker(e->name)))
                return true;
            at += sizeof *e + e->len;
        }
    }
    return true;
}

static enum bird_prefetch_result bird_prefetch(const char *image, const char *run, size_t *bytes)
{
    *bytes = 0;
    int watch = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    if (watch < 0)
        return PREFETCH_UNAVAILABLE;
    enum bird_prefetch_result result = PREFETCH_UNAVAILABLE;
    if (inotify_add_watch(watch, run, IN_CREATE | IN_MOVED_TO | IN_CLOSE_WRITE | IN_DELETE_SELF | IN_MOVE_SELF) < 0)
        goto close_watch;
    /* Arm before checking pre-existing leases: a short-lived request is still an event. */
    if (prefetch_active(run) || prefetch_event(watch)) { result = PREFETCH_CANCELLED; goto close_watch; }
    int fd = open(image, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0)
        goto close_watch;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode))
        goto close_image;
    char buf[BIRD_PREFETCH_CHUNK];
    while (*bytes < BIRD_PREFETCH_LIMIT) {
        if (prefetch_event(watch)) { result = PREFETCH_CANCELLED; goto close_image; }
        size_t want = BIRD_PREFETCH_LIMIT - *bytes;
        if (want > sizeof buf) want = sizeof buf;
        ssize_t got = read(fd, buf, want);
        if (got < 0) {
            if (errno == EINTR) continue;
            goto close_image;
        }
        if (!got) break;
        *bytes += (size_t)got;
    }
    result = PREFETCH_COMPLETE;
close_image:
    close(fd);
close_watch:
    close(watch);
    return result;
}
#endif
