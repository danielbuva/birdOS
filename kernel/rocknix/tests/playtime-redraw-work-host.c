/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Playtime ordinary input loop, original totals in memory only. */
#define _GNU_SOURCE
#include <assert.h>
#include "../../../apps/kit/bird-kit.h"

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static struct kit_event wait_fixture(int timeout);
#define main playtime_program_main
#define kit_wait_press wait_fixture
#include "../../../apps/playtime/screen.c"
#undef main
#undef kit_wait_press
#include "playtime-ordinary-fixture.h"

static const struct example {
    const char *name;
    int prep[3],n,press;
    enum view view;
    enum period period;
    enum by by;
    int selected,count;
    long first;
} cases[]={
    {"move",{0},0,KIT_DOWN,GAMES,ALL,BY_DAY,1,3,900},
    {"week",{0},0,KIT_X,GAMES,WEEK,BY_DAY,0,3,700},
    {"today",{KIT_X},1,KIT_X,GAMES,TODAY,BY_DAY,0,2,200},
    {"systems",{0},0,KIT_R1,SYSTEMS,ALL,BY_DAY,0,2,1600},
    {"history",{KIT_R1},1,KIT_R1,HISTORY,ALL,BY_DAY,0,6,400},
    {"history-week",{KIT_R1,KIT_R1},2,KIT_X,HISTORY,ALL,BY_WEEK,0,3,400},
    {"history-month",{KIT_R1,KIT_R1,KIT_X},3,KIT_X,HISTORY,ALL,BY_MONTH,0,2,1300},
};
static const struct example *current;
static int waits;
static struct kit_event wait_fixture(int timeout) {
    assert(timeout==-1);
#ifdef BIRD_FIRST_PICTURE
    measure_end();
    waits++;
    first_picture_capture();
    return (struct kit_event){KIT_PRESS,KIT_B};
#endif
    int step=waits++;
    if(step<current->n)return (struct kit_event){KIT_PRESS,current->prep[step]};
    if(step==current->n) {
        measure_begin();
        return (struct kit_event){KIT_PRESS,current->press};
    }
    measure_end();
    return (struct kit_event){KIT_PRESS,KIT_B};
}
static void run_case(const struct example *e)
{
    current=e;waits=0;
    /* Fresh aggregation buffers per ordinary run, not a journal read. */
    free(rows.at);rows=(struct rows){0};
    free(past.at);memset(&past,0,sizeof(past));
    free(played.at);memset(&played,0,sizeof(played));
    person[0]=0;fixture_totals();kit_open_inside(wait_one,NULL);
    show_time();
    assert(waits==e->n+2);
    if(e->view==GAMES) {
        assert(played.n==(size_t)e->count && played.at[0].seconds==e->first);
    } else {
        assert(rows.n==(size_t)e->count && rows.at[0].seconds==e->first);
    }
}
static void reference(const struct example *e)
{
    struct kit_list list=empty_list;
    list.selected=e->selected;
    build(e->view,e->period,e->by);
    draw_view(&list,e->view,e->period,e->by,0,false);
    assert(list.count==e->count && list.selected==e->selected);
}
int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    waits=0;person[0]=0;fixture_totals();
    first_picture_begin(argv[1]);
    kit_open_inside(wait_one,NULL);show_time();
    assert(waits==1 && played.n==3);
    return 0;
#endif
    if(argc==4) {
        for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++)if(!strcmp(argv[1],cases[i].name)) {
            run_case(&cases[i]);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++) {
        run_case(&cases[i]);memcpy(saved,kit_canvas(),sizeof(saved));
        reference(&cases[i]);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    free(rows.at);free(past.at);free(played.at);
    printf("Playtime %dx%d: seven actual press paths, exact aggregates/full raster\n",KIT_W,KIT_H);
    return 0;
}
