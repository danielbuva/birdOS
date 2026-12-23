/* Rejected warmup experiment, retained for guest replay only. */
#define _GNU_SOURCE
#include <stdio.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include "first-game-readahead.h"

int main(void)
{
    long io = syscall(SYS_ioprio_get, 1, 0);
    if (io < 0 || (io >> 13) != 3 || getpriority(PRIO_PROCESS, 0) != 19) {
        puts("bird-readahead status=unavailable bytes=0 reason=priority");
        return 0; /* Optional warming must not compete at normal priority. */
    }
    size_t bytes;
    enum bird_prefetch_result result = bird_prefetch("/flash/SYSTEM", "/run/bird", &bytes);
    printf("bird-readahead status=%s bytes=%zu\n",
           result == PREFETCH_COMPLETE ? "complete" :
           result == PREFETCH_CANCELLED ? "cancelled" : "unavailable", bytes);
    return result == PREFETCH_UNAVAILABLE ? 1 : 0;
}
