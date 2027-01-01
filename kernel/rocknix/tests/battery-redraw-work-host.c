/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Battery redraws, original in-memory snapshots; no gauge or journal. */
#define main battery_program_main
#include "../../../apps/battery/battery.c"
#undef main
#include <assert.h>

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
enum {HISTORY,GAMES_COLD,GAMES_WARM,MOVE,GAUGE,MODES};
static const char *const names[]={"history","games-cold","games-warm","move","gauge"};
static struct mark marks[]={
    {.type='a',.boot="original",.state='d',.percent=100,.epoch=1799913600},
    {.type='a',.boot="original",.state='d',.percent=82,.epoch=1799935200},
    {.type='a',.boot="original",.state='c',.percent=70,.epoch=1799956800},
    {.type='a',.boot="original",.state='d',.percent=63,.epoch=1800000000},
};
static void setup(int mode)
{
    kit_open_inside(wait_one,NULL);
    memset(&history,0,sizeof(history));list=(struct kit_list){0};listed=0;
    percent=63;cable=false;epoch=1800000000;
    history.games=(struct use){7200,20};history.menu=(struct use){10800,12};history.asleep=(struct use){14400,3};
    history.marks=marks;history.count=sizeof(marks)/sizeof(*marks);
    history.title_count=5;
    history.titles[0]=(struct title_use){"/original/Original Slow.gb",{9600,20}};
    history.titles[1]=(struct title_use){"/original/Original Fast A.gb",{3600,12}};
    history.titles[2]=(struct title_use){"/original/Original Fast B.gb",{7200,24}};
    history.titles[3]=(struct title_use){"/original/Original Early.gb",{1199,5}};
    history.titles[4]=(struct title_use){"/original/Original Short.gb",{1200,4}};
    if(mode==HISTORY)draw(NOW);
    else if(mode==GAMES_COLD)draw(LAST_DAY);
    else if(mode==GAMES_WARM){draw(GAMES);draw(LAST_DAY);}
    else if(mode==MOVE)draw(GAMES);
    else draw(LAST_DAY);
}
static int target(int mode)
{
    return mode==HISTORY?LAST_DAY:mode==GAUGE?NOW:GAMES;
}
static void press_redraw(int mode)
{
    if(mode==MOVE)assert(kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    else draw(target(mode));
}
static void verify(int mode)
{
    if(target(mode)==GAMES) {
        assert(listed==3 && order[0]==1 && order[1]==2 && order[2]==0);
        assert(!strcmp(game_label(NULL,0),"Original Fast A") && !strcmp(game_label(NULL,1),"Original Fast B"));
        assert(list.selected==(mode==MOVE?1:0));
    }
    assert(percent==63 && history.count==4);
}
#ifdef BATTERY_AXIS_REFERENCE
static void axis_reference(void)
{
    enum { LEFT=72, TOP=80+(KIT_H-480)/2, HIGH=300 };
    static uint32_t actual[KIT_W*KIT_H];
    setup(HISTORY);press_redraw(HISTORY);verify(HISTORY);
    memcpy(actual,kit_canvas(),sizeof(actual));
    kit_page("LAST 24 HOURS");
    /* The original numeric ticks are separate from the bars and grid. */
    for(int p=0;p<=100;p+=50) {
        char label[8];snprintf(label,sizeof(label),"%d",p);
        kit_text_right(LEFT-10,TOP+HIGH-p*HIGH/100-6,2,KIT_QUIET,label);
    }
    for(int y=TOP-8;y<TOP+HIGH+20;y++)
        assert(!memcmp(actual+y*KIT_W,kit_canvas()+y*KIT_W,LEFT*sizeof(uint32_t)));
    puts("PASS exact ordinary history axis labels and positions");
}
#endif

int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
    setup(HISTORY);assert(percent==63 && history.count==4);
    measure_end();
    first_picture_capture();
    return 0;
#endif
    if(argc==4) {
        for(int mode=0;mode<MODES;mode++)if(!strcmp(argv[1],names[mode])) {
            setup(mode);measure_begin();press_redraw(mode);measure_end();verify(mode);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
#ifdef BATTERY_AXIS_REFERENCE
    axis_reference();
#endif
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=0;mode<MODES;mode++) {
        setup(mode);press_redraw(mode);verify(mode);
        memcpy(saved,kit_canvas(),sizeof(saved));
        /* A fresh full paint of the same selected page must match. */
        draw(target(mode));verify(mode);
        assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("Battery %dx%d: five ordinary redraws, exact rank/state/full raster\n",KIT_W,KIT_H);
    return 0;
}
