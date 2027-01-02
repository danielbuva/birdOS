/* Short waits for the players in Radio, TV and Warbler Deck.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_PLAYER_START_H
#define BIRD_PLAYER_START_H

#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static inline long player_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000L + t.tv_nsec / 1000000L;
}

static inline int player_pidfd(pid_t child)
{
#ifdef SYS_pidfd_open
    return (int)syscall(SYS_pidfd_open, child, 0);
#else
    (void)child;
    return -1;
#endif
}

/* Reap just our child. A helper that stops answering cannot hold the app
 * open. Use the same short checks as before if process watches are missing. */
static inline int player_finish(pid_t child, int grace_ms)
{
    if (child <= 0)
        return -1;
    long until = player_ms() + grace_ms;
    struct pollfd gone = { .fd = player_pidfd(child), .events = POLLIN };
    int status;
    for (;;) {
        pid_t r = waitpid(child, &status, WNOHANG);
        if (r == child || (r < 0 && errno != EINTR)) {
            if (gone.fd >= 0)
                close(gone.fd);
            return r == child && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
        }
        long left = until - player_ms();
        if (left <= 0 || (poll(&gone, 1, gone.fd < 0 && left > 5 ? 5 : (int)left) < 0 && errno != EINTR))
            break;
    }
    if (gone.fd >= 0)
        close(gone.fd);
    kill(child, SIGKILL);
    while (waitpid(child, NULL, 0) < 0 && errno == EINTR)
        ;
    return -1;
}

static inline int player_connect(const struct sockaddr_un *address)
{
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd >= 0 && connect(fd, (const struct sockaddr *)address, sizeof(*address))) {
        int why = errno;
        close(fd);
        errno = why;
        return -1;
    }
    return fd;
}

/* A busy player can read the rest of the command a moment later. Only
 * start the deadline if a write actually has to wait. */
static inline int player_send(int fd, const char *line)
{
    size_t left = strlen(line);
    long until = 0;
    while (left) {
        ssize_t n = send(fd, line, left, MSG_DONTWAIT | MSG_NOSIGNAL);
        if (n > 0) {
            line += n;
            left -= (size_t)n;
            continue;
        }
        if (!n || (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK))
            return 0;
        if (!until)
            until = player_ms() + 250;
        long ms = until - player_ms();
        struct pollfd room = { .fd = fd, .events = POLLOUT };
        if (ms <= 0 || (poll(&room, 1, (int)ms) < 0 && errno != EINTR))
            return 0;
    }
    return 1;
}

/* mpv creates its socket a moment after it starts. Wake when the socket
 * appears or the player exits. A socket can exist just before listen(). */
static inline int player_socket_wait(pid_t *child, const struct sockaddr_un *address,
                                     int (*wait_ready)(struct pollfd *, nfds_t, int))
{
    if (*child <= 0)
        return -1;
    long until = player_ms() + 3000;
    struct pollfd watch[] = {
        { .fd = player_pidfd(*child), .events = POLLIN },
        { .fd = inotify_init1(IN_CLOEXEC | IN_NONBLOCK), .events = POLLIN },
    };
    char dir[sizeof(address->sun_path)];
    strcpy(dir, address->sun_path);
    char *slash = strrchr(dir, '/');
    if (slash == dir)
        dir[1] = 0;
    else if (slash)
        *slash = 0;
    if (watch[1].fd >= 0 && inotify_add_watch(watch[1].fd, slash ? dir : ".", IN_CREATE | IN_MOVED_TO) < 0) {
        close(watch[1].fd);
        watch[1].fd = -1;
    }
    int fd;
    while ((fd = player_connect(address)) < 0) {
        int missing = errno == ENOENT;
        if (watch[0].fd < 0 && waitpid(*child, NULL, WNOHANG) == *child) {
            *child = 0;
            break;
        }
        long left = until - player_ms();
        if (left <= 0)
            break;
        if ((!missing || watch[0].fd < 0 || watch[1].fd < 0) && left > 5)
            left = 5;
        if (wait_ready(watch, 2, (int)left) < 0 && errno != EINTR)
            break;
        if (watch[0].revents)
            break;
        if (watch[1].revents) {
            char events[4096];
            (void)!read(watch[1].fd, events, sizeof(events));
        }
    }
    for (int i = 0; i < 2; i++)
        if (watch[i].fd >= 0)
            close(watch[i].fd);
    return fd;
}

static inline int player_socket(pid_t *child, const struct sockaddr_un *address)
{
    return player_socket_wait(child, address, poll);
}

#endif
