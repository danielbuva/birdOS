/* SPDX-License-Identifier: GPL-2.0-or-later
 * Actual app's result page on the ordinary kit; no graphics-device calls. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include "bird-kit.h"
static char chip_name[]="Original Test GPU", driver[]="Driver 1.2.3";
#include "../../../apps/vulkan/page-text.h"
#include "first-picture-fixture.h"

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
#ifdef BIRD_FIRST_PICTURE
int main(int argc,char **argv)
#else
int main(void)
#endif
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
#endif
    kit_open_inside(none,NULL);
    draw_page();
#ifdef BIRD_FIRST_PICTURE
    measure_end();
#endif
    assert(ink(0,0,KIT_W,70)>0);          /* heading */
    assert(ink(24,80,424,106)>0);        /* chip */
    assert(ink(24,106,424,140)>0);       /* driver */
    assert(ink(24,180,414,250)>0);       /* description */
    assert(ink(24,250,414,390)>0);       /* explanatory note */
    assert(ink(0,KIT_H-45,KIT_W,KIT_H-11)>0);      /* exit/run hint */
    assert(!ink(440,90,KIT_W<700?KIT_W:700,350));       /* reserved for cube */
    assert(!ink(0,140,KIT_W,180));      /* separation above description */
    assert(!ink(0,390,KIT_W,KIT_H-45));      /* separation above hints */
#ifdef BIRD_FIRST_PICTURE
    first_picture_capture();
#else
    puts("whole Vulkan text page: six nonempty regions, cube and two gaps clear");
#endif
    return 0;
}
