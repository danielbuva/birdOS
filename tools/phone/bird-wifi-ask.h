/* Wi-Fi turned off by hand: ask before an app that needs it goes on. Call this,
 * with the app's own title, just before "bird-phone online" or "ask"
 * (docs/WIFI.md). A turns Wi-Fi on, and the app carries on. B goes back.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_WIFI_ASK_H
#define BIRD_WIFI_ASK_H
#include <errno.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#include "bird-kit.h"

#ifndef BIRD_WIFI_OFF_MARK
#define BIRD_WIFI_OFF_MARK "/storage/bird-data/Bird/state/wifi-off"
#endif
#ifndef BIRD_NETWORK_SCRIPT
#define BIRD_NETWORK_SCRIPT "/flash/bird/bird-network.sh"
#endif

extern char **environ;

static inline void wifi_ask_on(const char *title)
{
    const char *const argv[] = {"/bin/bash", BIRD_NETWORK_SCRIPT, "want", NULL};
    pid_t pid;
    int status;
    if (access(BIRD_WIFI_OFF_MARK, F_OK) || !kit_confirm(title, "Wi-Fi is off", "TURN ON", "BACK"))
        return;
    if (!posix_spawn(&pid, argv[0], NULL, NULL, (char *const *)argv, environ))
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
            ;
}
#endif
