/* SPDX-License-Identifier: GPL-2.0-or-later
 * The choice on a handheld without sticks. Missing means the original
 * per-game rules. Never rewrite the list of games to change the override.
 * The two freestanding readers supply the same file operations themselves. */
#ifndef BIRD_DPAD_MODE_H
#define BIRD_DPAD_MODE_H

#ifndef BIRD_DPAD_DIR
#define BIRD_DPAD_DIR "/storage/bird-data/Bird/state"
#endif
#define BIRD_DPAD_MODE BIRD_DPAD_DIR "/dpad-mode"
#ifndef BIRD_DPAD_ARROWS
#define BIRD_DPAD_ARROWS "/run/bird/dpad-arrows"
#endif
#ifndef BIRD_DPAD_DEVICE
#define BIRD_DPAD_DEVICE "/sys/devices/platform/rocknix-singleadc-joypad/dpad_stick"
#endif

enum { PAD_BAD = -1, PAD_BUTTONS, PAD_STICK, PAD_PER_GAME };

#ifdef BIRD_DPAD_SMALL
#define pad_read sys_read
#define pad_write sys_write
#define pad_close sys_close
#define pad_sync sys_fsync
#define pad_open fixed_open
#define pad_create fixed_create
#define pad_unlink fixed_unlink
#define pad_rename fixed_rename
#define PAD_NOFOLLOW 0100000  /* AArch64 */
#else
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
#define pad_read read
#define pad_write write
#define pad_close close
#define pad_sync fsync
#define pad_open open
#define pad_create open
#define pad_unlink unlink
#define pad_rename rename
#define PAD_NOFOLLOW O_NOFOLLOW
#endif

static inline int pad_unlocked(void)
{
    int fd = (int)pad_open(BIRD_DPAD_DIR "/lock", O_RDONLY | O_NONBLOCK | O_CLOEXEC | PAD_NOFOLLOW);
    if (fd >= 0) {
        pad_close(fd);
        return 0;
    }
#ifdef BIRD_DPAD_SMALL
    return fd == -2;
#else
    return errno == ENOENT;
#endif
}

static inline int pad_choice(void)
{
    char v[3];
    int fd = (int)pad_open(BIRD_DPAD_MODE, O_RDONLY | O_NONBLOCK | O_CLOEXEC | PAD_NOFOLLOW);
    if (fd < 0) {
#ifdef BIRD_DPAD_SMALL
        return fd == -2 ? PAD_PER_GAME : PAD_BAD;
#else
        return errno == ENOENT ? PAD_PER_GAME : PAD_BAD;
#endif
    }
    long n = pad_read(fd, v, sizeof(v));
    pad_close(fd);
    return n == 2 && v[1] == '\n' && v[0] >= '0' && v[0] <= '2' ? v[0] - '0' : PAD_BAD;
}

static inline int pad_live(const char *device)
{
    char v;
    int fd = (int)pad_open(device, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return PAD_BAD;
    long n = pad_read(fd, &v, 1);
    pad_close(fd);
    return n == 1 && (v == '0' || v == '1') ? v - '0' : PAD_BAD;
}

static inline int pad_apply(const char *device, int mode)
{
    int fd = (int)pad_open(device, O_WRONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    long n = pad_write(fd, mode ? "1\n" : "0\n", 2);
    return !pad_close(fd) && n == 2;
}

enum { PAD_TOGGLE = PAD_PER_GAME + 1, PAD_CYCLE };

/* Only the current input owner may change the choice. Use a fresh file
 * next to it. A failed update must not turn into a change to one game.
 * Menus pass no device, so their arrows always stay arrows.
 * Return the mode that was saved, or PAD_BAD. A menu needs the stored
 * value both to validate the record and to choose its successor. */
static inline int pad_update(int mode, const char *device)
{
    const char *tmp = BIRD_DPAD_MODE ".new";
    int before = device ? pad_live(device) : PAD_BUTTONS;
    if (before < 0 || mode < 0 || mode > PAD_CYCLE ||
        (device && mode > PAD_STICK && mode != PAD_TOGGLE) || !pad_unlocked())
        return PAD_BAD;
    int prev = pad_choice();
    if (prev == PAD_BAD)
        return PAD_BAD;
    if (mode == PAD_TOGGLE)
        mode = (device ? before : prev) != PAD_STICK;
    else if (mode == PAD_CYCLE)
        mode = prev == PAD_BUTTONS ? PAD_PER_GAME : prev == PAD_STICK ? PAD_BUTTONS : PAD_STICK;
    char text[2] = {(char)('0' + mode), '\n'};
    int fd = (int)pad_create(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | PAD_NOFOLLOW | O_NONBLOCK, 0600);
    if (fd < 0) return PAD_BAD;
    int ready = pad_write(fd, text, 2) == 2 && !pad_sync(fd);
    if (pad_close(fd) || !ready || (device && !pad_apply(device, mode))) {
        pad_unlink(tmp);
        return PAD_BAD;
    }
    if (pad_rename(tmp, BIRD_DPAD_MODE)) {
        if (device) (void)pad_apply(device, before);
        pad_unlink(tmp);
        return PAD_BAD;
    }
    fd = (int)pad_open(BIRD_DPAD_DIR, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        (void)pad_sync(fd);
        pad_close(fd);
    }
    return mode;
}

static inline int pad_choose(int mode, const char *device)
{
    return mode <= PAD_PER_GAME && pad_update(mode, device) != PAD_BAD;
}

#undef pad_read
#undef pad_write
#undef pad_close
#undef pad_sync
#undef pad_open
#undef pad_create
#undef pad_unlink
#undef pad_rename
#undef PAD_NOFOLLOW
#endif
