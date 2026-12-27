/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The SD card did not store something it was given (docs/SD_CARD.md, "A card that refuses
 * writes"): it is worn out, or has one bad place. In both cases saves may be lost. Said once a start: a line in the menu now, or when the game is left, and the
 * mark, which is in memory, lets supervisor.sh say more before the next game. */
#pragma once
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#if __has_include("bird-notice.h") /* the image's build: -I/contract */
#include "bird-notice.h"
#else
#include "../../launcher/bird-notice.h"
#endif

#ifndef CARD_REFUSES /* a test has its own */
#define CARD_REFUSES "/run/bird/card-refuses"
#endif

static int card_refuses(void)
{
    int fd = open(CARD_REFUSES, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
    if (fd < 0)
        return errno == EEXIST ? 0 : -1;
    close(fd);
    return bird_notice("warning", 10000, "saves-may-be-lost");
}
