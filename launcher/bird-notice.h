/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A small message in the menu, from any other program (docs/MENU.md, The toast):
 *     bird_notice("notice", 3000, "box-art-finished");
 * The menu knows the words by their name, in the person's language, and says each once
 * until the handheld is switched off, a save that isn't on the card each time. During a game,
 * before applications are ready, or while the lid is closed, the message waits in its file.
 * Nobody waits for anything here, and a menu that isn't there is no error. Returns 0, or -1
 * when the file could not be written. bird_notice_over(NAME) takes back one that still
 * waits and is no longer true. */
#pragma once
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#ifndef BIRD_NOTICE_FILE /* a test has its own */
#define BIRD_NOTICE_FILE "/run/bird/menu-notice"
#endif

/* The word alone: the menu looks at the file that waits. */
static __attribute__((unused)) void bird_notice_look(void)
{
    static const char menu[] = "\0bird-menu-level"; /* bird-level.h */
    struct sockaddr_un to = {.sun_family = AF_UNIX};
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return;
    memcpy(to.sun_path, menu, sizeof(menu) - 1);
    (void)!sendto(fd, "Notice", 6, 0, (struct sockaddr *)&to,
                  (socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof(menu) - 1));
    close(fd);
}

static __attribute__((unused)) int bird_notice(const char *kind, unsigned ms, const char *name)
{
    char line[64], temp[64], waiting = 0;
    int length = snprintf(line, sizeof(line), "%s %u %s\n", kind, ms, name);
    if (length < 0 || length >= (int)sizeof(line))
        return -1;
    /* A warning nobody has read yet isn't pushed out by a notice. */
    int fd = open(BIRD_NOTICE_FILE, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        (void)!read(fd, &waiting, 1);
        close(fd);
    }
    if (waiting == 'w' && kind[0] != 'w')
        return 0;
    snprintf(temp, sizeof(temp), BIRD_NOTICE_FILE ".%d", (int)getpid());
    fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return -1;
    int bad = write(fd, line, (size_t)length) != length;
    bad |= close(fd) != 0;
    if (bad || rename(temp, BIRD_NOTICE_FILE)) {
        unlink(temp);
        return -1;
    }
    bird_notice_look();
    return 0;
}

static __attribute__((unused)) void bird_notice_over(const char *name)
{
    char line[64], waits[64] = "";
    int fd = open(BIRD_NOTICE_FILE, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    ssize_t n = read(fd, line, sizeof(line) - 1);
    close(fd);
    line[n > 0 ? n : 0] = 0;
    if (sscanf(line, "%*s %*u %63s", waits) == 1 && !strcmp(waits, name))
        unlink(BIRD_NOTICE_FILE);
}
