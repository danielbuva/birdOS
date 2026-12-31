/* Test-only poll observer for an actual ordinary app on the fake kit panel. */
#include <assert.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>

int __real_poll(struct pollfd *,nfds_t,int);
int __wrap_poll(struct pollfd *fds,nfds_t count,int limit)
{
    static FILE *log;
    if (!log) {
        const char *path=getenv("BIRD_IDLE_POLL_LOG");assert(path);
        log=fopen(path,"wb");assert(log);
    }
    assert(fprintf(log,"%d\n",limit)>0 && !fflush(log));
    return __real_poll(fds,count,limit);
}
