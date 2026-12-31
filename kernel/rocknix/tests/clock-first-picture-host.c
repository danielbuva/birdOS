/* V3: actual Clock home paint to first wait with fixed ordinary UTC time.
 * No actual alarm, clock settings, timerfd, device or sound activity. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "../../../apps/kit/bird-kit.h"
#include "first-picture-fixture.h"

static int fixed_clock(clockid_t id,struct timespec *out)
{
    assert(id==CLOCK_REALTIME);
    out->tv_sec=1800000000;out->tv_nsec=0;return 0;
}
static struct kit_event no_input(int limit,void *data)
{
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static struct kit_event first_wait(int timeout)
{
    assert(timeout==1001);
    measure_end();
    first_picture_capture();
    return (struct kit_event){KIT_QUIT,0};
}
#define clock_gettime fixed_clock
#define kit_wait_press first_wait
#define main clock_program_main
#include "../../../apps/clock/clock.c"
#undef main
#undef kit_wait_press
#undef clock_gettime

int main(int argc,char **argv)
{
    assert(argc==2);
    assert(!setenv("TZ","UTC",1));tzset();
    strcpy(data.zone,"UTC");assert(clock_next(&data)==-1);
    first_picture_begin(argv[1]);
    kit_open_inside(no_input,NULL);
    enum page page=CLOCK;
    clock_page(&page);
    assert(quit && page==CLOCK && !data.alarms && !sound);
    return 0;
}
