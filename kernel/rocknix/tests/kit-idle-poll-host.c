/* Q7: trace the real kit poll deadline on a host-only fake panel/pad. */
#include <assert.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include "bird-kit.h"
static FILE *log_file;
int __real_poll(struct pollfd *,nfds_t,int);
int __wrap_poll(struct pollfd *p,nfds_t n,int timeout)
{
    fprintf(log_file,"%d\n",timeout);
    fflush(log_file);
    return __real_poll(p,n,timeout);
}
int main(void)
{
    log_file=fopen(getenv("BIRD_IDLE_POLL_LOG"),"wb");
    assert(log_file && kit_open(0));
    kit_page("ORIGINAL IDLE");
    kit_help("B BACK");
    for(;;){
        struct kit_event e=kit_wait_press(-1);
        if(e.type==KIT_QUIT || (e.type==KIT_PRESS && e.code==KIT_B))break;
    }
    kit_close();
    fclose(log_file);
    return 0;
}
