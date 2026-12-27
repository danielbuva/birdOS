/* Foreground message for a reported Wi-Fi result; no network action here.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_BROWSER_NETWORK_WORDS_H
#define BIRD_BROWSER_NETWORK_WORDS_H
#include "bird-kit.h"
#include <stdio.h>

static inline const char *browser_net_words(int code, char *message, size_t size)
{
    switch (code) {
    case 69: return "This card has no Wi-Fi part. Add it in Settings > Applications.";
    case 78: return "No Wi-Fi network is saved yet. Connect in Settings > Network > Wi-Fi.";
    case 75:
    case 77:
        snprintf(message, size, "%s\n%s", kit_word(code == 77 ? "Wi-Fi is off" : "Couldn't join Wi-Fi"),
                 kit_word("Set up Wi-Fi in Settings > Network > Wi-Fi"));
        return message;
    }
    return "Wi-Fi stopped working. Exit the browser and open it again.";
}
#endif
