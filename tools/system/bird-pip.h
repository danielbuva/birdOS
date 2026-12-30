// SPDX-License-Identifier: GPL-2.0-or-later
/* Picture in picture (docs/PIP.md): a small video over a RetroArch game. Two
 * programs share one file in memory. bird-pip plays the video, draws each of its
 * pictures into the file and reads the buttons while the window has them. The
 * game's program copies the newest picture onto the plane above the game
 * (bird-frame.h) and stands still while the window has the buttons (bird-menu.h).
 *
 * Nothing exists until somebody chooses VIDEO WINDOW. */
#ifndef BIRD_PIP_H
#define BIRD_PIP_H
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird-player.h"

#ifndef BIRD_PIP_FILE
#define BIRD_PIP_FILE "/run/bird/pip"
#endif
#ifndef BIRD_PIP_PROGRAM
#define BIRD_PIP_PROGRAM "/usr/bin/bird-pip"
#endif
#ifndef BIRD_PIP_PLAYER
#define BIRD_PIP_PLAYER "/usr/bin/mpv"   /* absent: the video player was left out */
#endif
#ifndef BIRD_PIP_SETTING
#define BIRD_PIP_SETTING "/storage/bird-data/Bird/state/pip"
#endif

#define BIRD_PIP_MAGIC 0x31706962u /* "bip1" */
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#define BIRD_PIP_PANEL_W ((int)BIRD_DEVICE_FB_WIDTH)
#else
#define BIRD_PIP_PANEL_W 720
#endif
enum { BIRD_PIP_MAX_W = 400, BIRD_PIP_MAX_H = 300, BIRD_PIP_BAR_W = BIRD_PIP_PANEL_W, BIRD_PIP_BAR_H = BIRD_PIP_PANEL_W < 720 ? 54 : 52,
       BIRD_PIP_BORDER = 3, BIRD_PIP_MARGIN = 8 };

struct bird_pip_shared {
    uint32_t magic;
    int32_t pid;          /* the player */
    uint32_t seq;         /* goes up with every change of anything below it */
    uint32_t front;       /* which of px is complete */
    int32_t x, y, w, h;   /* the window on the panel; w 0: no picture yet */
    int32_t focus;        /* the game's program sets it, the player clears it */
    int32_t covered;      /* the game's menu is open: the video waits */
    int32_t game_sound;   /* 1: the video is silent and the game is heard */
    int32_t leaving;      /* the player is on its way out */
    int32_t bar_y;        /* where the help lines are, while focus */
    uint16_t bar[BIRD_PIP_BAR_W * BIRD_PIP_BAR_H];     /* RGBA4444 */
    uint16_t px[2][BIRD_PIP_MAX_W * BIRD_PIP_MAX_H];
};

/* The window, or NULL. create: the player's side. */
static inline struct bird_pip_shared *bird_pip_map(bool create)
{
    int fd = open(BIRD_PIP_FILE, (create ? O_RDWR | O_CREAT : O_RDWR) | O_CLOEXEC, 0600);
    struct stat st;
    void *at = MAP_FAILED;
    if (fd < 0)
        return NULL;
    if ((!create || !ftruncate(fd, sizeof(struct bird_pip_shared))) && !fstat(fd, &st) &&
        st.st_size == (off_t)sizeof(struct bird_pip_shared))
        at = mmap(NULL, sizeof(struct bird_pip_shared), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    return at == MAP_FAILED ? NULL : (struct bird_pip_shared *)at;
}

static inline void bird_pip_unmap(struct bird_pip_shared *p)
{
    if (p)
        munmap(p, sizeof(*p));
}

/* Its player is still there. A player that was killed leaves the file. */
static inline bool bird_pip_alive(const struct bird_pip_shared *p)
{
    return p && p->magic == BIRD_PIP_MAGIC && !p->leaving && p->pid > 1 && !kill(p->pid, 0);
}

static inline bool bird_pip_video(const char *path)
{
    static const char *const ends[] = { ".avi", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4",
                                        ".mpeg", ".mpg", ".ts", ".webm" };
    const char *dot = strrchr(path, '.');
    size_t i;
    for (i = 0; dot && i < sizeof(ends) / sizeof(*ends); i++)
        if (!strcasecmp(dot, ends[i]))
            return true;
    return false;
}

/* The systems that leave the processor room for a video beside the game
 * (docs/PIP.md), by their folder under ROMS. */
static inline bool bird_pip_room(const char *content)
{
    static const char *const folders[] = {
        "A2600", "A5200", "A7800", "ARDUBOY", "ATARI800", "CHANNELF", "CHIP8", "COLECO", "FC", "GB",
        "GBA", "GBC", "GG", "GW", "INTV", "LYNX", "MD", "MEGADUCK", "MS", "MSX", "NGP", "ODYSSEY2",
        "PCE", "POKEMINI", "SEGAPICO", "SG1000", "SGB", "SNES", "SUPERGRAFX", "SUPERVISION",
        "UZEBOX", "VECTREX", "WS" };
    const char *at = content ? strstr(content, "/roms/") : NULL, *end;
    size_t i;
    if (!at || !(end = strchr(at += 6, '/')))
        return false;
    for (i = 0; i < sizeof(folders) / sizeof(*folders); i++)
        if (strlen(folders[i]) == (size_t)(end - at) && !strncasecmp(at, folders[i], (size_t)(end - at)))
            return true;
    return false;
}

/* The video watched last that is still there: the log of launches, newest last. */
static inline bool bird_pip_last(char *path, size_t size)
{
    char text[8192 + 1], log[sizeof(PLAYER_ROOT "players//recent.txt") + PLAYER_ID];
    struct stat st;
    int fd = open(player_file(log, sizeof(log), "recent.txt"), O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0)
        return false;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0) {
        close(fd);
        return false;
    }
    bool skipped = st.st_size > 8192;
    size_t end = skipped ? 8192 : (size_t)st.st_size;
    ssize_t n = pread(fd, text, end, st.st_size - (off_t)end);
    close(fd);
    if (n != (ssize_t)end)
        return false;
    /* Match Recent. A damaged line must not hide newer ones or turn part
     * of a path into the name of a different video. */
    while (end) {
        size_t start = end, i;
        while (start && text[start - 1] != '\n')
            start--;
        if (!start && skipped)
            break;
        if (end > start && text[end - 1] == '\r')
            end--;
        if (start < end && text[start] == '/' && end - start < size) {
            char *line = text + start;
            text[end] = 0;
            for (i = start; i < end; i++)
                if ((unsigned char)text[i] < 32 || text[i] == 127)
                    break;
            if (i == end && bird_pip_video(line) && !stat(line, &st) && S_ISREG(st.st_mode) &&
                !access(line, R_OK)) {
                memcpy(path, line, end - start + 1);
                return true;
            }
        }
        end = start ? start - 1 : 0;
    }
    return false;
}

/* The setting, a player to play with, and something to play. */
static inline bool bird_pip_offered(void)
{
    char word[8] = "", path[2048];
    int fd = open(BIRD_PIP_SETTING, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    ssize_t n = fd < 0 ? 0 : read(fd, word, sizeof(word) - 1);
    if (fd >= 0)
        close(fd);
    return !(n >= 3 && !memcmp(word, "off", 3)) && !access(BIRD_PIP_PROGRAM, X_OK) &&
           !access(BIRD_PIP_PLAYER, X_OK) && bird_pip_last(path, sizeof(path));
}
#endif
