/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What the first port after a start needs: PortMaster's few files in order
 * (prepare-ports.sh, a quarter of a second) and an empty folder for Python.
 * It runs beside the display's and the sound's start. run-content.sh did this on its
 * own, slower way, where a port also had no in-game menu. The first copy of
 * PortMaster to a card stays that script's work: provider() asks for its mark. */
#ifndef BIRD_PORT_READY_H
#define BIRD_PORT_READY_H
#ifndef PORT_PREPARE
#define PORT_PREPARE "/flash/bird/prepare-ports.sh"
#endif

/* The mark of this start is the one that the first copy left. */
static bool ports_marked(void)
{
    char now[256], whole[256];
    return load(PORTS_READY, now, sizeof(now)) > 0 && load(PORT_PROVIDER, whole, sizeof(whole)) > 0 &&
           !strcmp(now, whole);
}

/* 0: there is nothing to do. */
static pid_t ports_prepare(void)
{
    mkdir(PORT_CACHE, 0700);
    return ports_marked() ? 0 : spawn((char *const[]){ PORT_PREPARE, NULL });
}

/* It says why not in port-notice, as before. */
static bool ports_prepared(pid_t pid)
{
    int status;
    if (!pid)
        return true;
    return pid > 0 && waitpid(pid, &status, 0) == pid && !status && ports_marked();
}
#endif
