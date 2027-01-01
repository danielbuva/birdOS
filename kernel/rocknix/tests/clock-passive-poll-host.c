/* Observe whether the ordinary passive Clock pages arm a process timer. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/timerfd.h>

int __real_timerfd_create(clockid_t, int);
int __wrap_timerfd_create(clockid_t id, int flags)
{
    const char *path=getenv("BIRD_CLOCK_TIMER_LOG");
    assert(path);
    FILE *file=fopen(path,"a");
    assert(file && fputs("timerfd\n",file)>=0 && !fclose(file));
    return __real_timerfd_create(id,flags);
}
