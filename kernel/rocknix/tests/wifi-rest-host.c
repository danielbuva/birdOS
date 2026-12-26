/* bird-standby's Wi-Fi rest on a pretend rfkill file. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#define WIFI_RFKILL "rfkill"
#define WIFI_RESTING "resting"
#define WIFI_REST_LOCK "lock"
#include "bird-wifi-rest.h"

static int writes(int *soft)
{
    unsigned char event[8];
    int n = 0;
    FILE *in = fopen(WIFI_RFKILL, "r");
    while (in && fread(event, sizeof(event), 1, in) == 1) {
        n++;
        *soft = event[6];
    }
    if (in)
        fclose(in);
    return n;
}

static void until(int count, int *soft)
{
    for (int i = 0; i < 500 && writes(soft) < count; i++)
        usleep(10000);
    if (writes(soft) != count) {
        fprintf(stderr, "%d writes, wanted %d\n", writes(soft), count);
        exit(1);
    }
}

int main(void)
{
    int soft = -1;
    /* Each write is added to the file, so the last one can be read. */
    FILE *out = fopen(WIFI_RFKILL, "w");
    fclose(out);
    wifi_radio_wanted(true);
    until(1, &soft);
    if (soft != 1)
        return fprintf(stderr, "asleep, not blocked\n"), 1;
    unlink(WIFI_RFKILL);
    fclose(fopen(WIFI_RFKILL, "w"));

    /* The sleeping one is held back, and the handheld wakes meanwhile. */
    int held = open(WIFI_REST_LOCK, O_WRONLY | O_CREAT, 0600);
    flock(held, LOCK_EX);
    wifi_radio_wanted(true);
    wifi_radio_wanted(false);
    usleep(100000);
    if (writes(&soft))
        return fprintf(stderr, "wrote past the lock\n"), 1;
    close(held);
    for (int i = 0; i < 500 && writes(&soft) < 1; i++)
        usleep(10000);
    usleep(300000);
    if (!writes(&soft) || soft != 0)
        return fprintf(stderr, "awake, and left blocked\n"), 1;
    puts("wifi rest: ok");
    return 0;
}
