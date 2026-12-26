/* Sound that goes on outside the app that started it (docs/MUSIC.md). The
 * names and the one message both sides share. SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_MUSIC_H
#define BIRD_MUSIC_H

#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#ifndef BIRD_MUSIC_RUN
#define BIRD_MUSIC_RUN "/run/bird"
#endif
#define BIRD_MUSIC_SOCKET BIRD_MUSIC_RUN "/music.sock" /* datagrams to the keeper */
#define BIRD_MUSIC_PLAYER BIRD_MUSIC_RUN "/music-mpv.sock" /* mpv's JSON IPC */
#define BIRD_MUSIC_NOW BIRD_MUSIC_RUN "/music.now" /* state, title, volume, in games, address */
/* Held while music should go on behind a closed lid: bird-standby then stops
 * the game or film that is open and lets only the sound go on. */
#define BIRD_MUSIC_AWAKE BIRD_MUSIC_RUN "/music-awake"
/* Made by bird-audio when Bluetooth headphones are lost: the sound behind a
 * closed lid ends (bird-standby). */
#define BIRD_MUSIC_LOST BIRD_MUSIC_RUN "/headphones-lost"
/* LID AUDIO (Settings > Screen & sound): the menu writes "off" or removes it. */
#ifndef BIRD_MUSIC_LID_SETTING
#define BIRD_MUSIC_LID_SETTING "/storage/bird-data/Bird/state/lid-sound"
#endif

/* One datagram. False when nothing keeps music, which costs one failed send. */
static inline int bird_music_tell(const char *text)
{
    struct sockaddr_un a = { .sun_family = AF_UNIX };
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return 0;
    strncpy(a.sun_path, BIRD_MUSIC_SOCKET, sizeof(a.sun_path) - 1);
    size_t n = strlen(text);
    int ok = sendto(fd, text, n, MSG_DONTWAIT | MSG_NOSIGNAL, (struct sockaddr *)&a, sizeof(a)) == (ssize_t)n;
    close(fd);
    return ok;
}

#endif
