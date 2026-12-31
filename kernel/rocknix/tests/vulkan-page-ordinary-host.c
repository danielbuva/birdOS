/* SPDX-License-Identifier: GPL-2.0-or-later
 * Actual app's result page on the ordinary kit; no graphics-device calls. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include "bird-kit.h"
static char chip_name[]="Original Test GPU", driver[]="Driver 1.2.3";
#include "../../../apps/vulkan/page-text.h"

static struct kit_event none(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int l,int t,int r,int b)
{
    unsigned n=0;
    uint32_t *p=kit_canvas();
    for(int y=t;y<b;y++)
        for(int x=l;x<r;x++) n+=p[y*KIT_W+x]!=KIT_BACK;
    return n;
}
int main(void)
{
    kit_open_inside(none,NULL);
    draw_page();
    assert(ink(0,0,KIT_W,70)>0);          /* heading */
    assert(ink(24,80,424,106)>0);        /* chip */
    assert(ink(24,106,424,140)>0);       /* driver */
    assert(ink(24,180,414,250)>0);       /* description */
    assert(ink(24,250,414,390)>0);       /* explanatory note */
    assert(ink(0,435,KIT_W,469)>0);      /* exit/run hint */
    assert(!ink(440,90,700,350));       /* reserved for cube */
    assert(!ink(0,140,KIT_W,180));      /* separation above description */
    assert(!ink(0,390,KIT_W,435));      /* separation above hints */
    puts("whole Vulkan text page: six nonempty regions, cube and two gaps clear");
    return 0;
}
