/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Radio home and choice lists, fictional labels and no player/service. */
#define main radio_program_main
#include "../../../apps/radio/app.c"
#undef main
#include <assert.h>

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
enum {HOME,HOME_LAST,CHOICE,SCROLL,MODES};
static const char *const names[]={"home","home-last","choice","scroll"};
static struct kit_list rows;
static int selected;
static void setup(int mode)
{
    kit_open_inside(wait_one,NULL);
    memset(&current,0,sizeof(current));memset(&player,0,sizeof(player));
    note=NULL;net=NET_NONE_SAVED;minutes=0;
    if(mode==HOME||mode==HOME_LAST) {
        if(mode==HOME_LAST) {
            strcpy(current.name,"Original Station");strcpy(current.url,"fictional");
            minutes=15;net=NET_UP;
        }
        rows=(struct kit_list){.label=home_label,.value=home_value};
        home_picture(&rows);
    } else {
        count=24;
        for(int i=0;i<count;i++)snprintf(choices[i].name,sizeof(choices[i].name),"Original genre %02d",i+1);
        rows=(struct kit_list){.label=choice_label};choice_picture("GENRE",&rows);
        if(mode==SCROLL){rows.selected=rows.rows-1;choice_picture("GENRE",&rows);}
    }
    selected=rows.selected+1;
}
static void redraw(void)
{
    assert(kit_list_event(&rows,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    assert(rows.selected==selected);
}
static void verify(int mode)
{
    assert(rows.selected==selected);
    if(mode==HOME_LAST)assert(!strcmp(current.name,"Original Station") && minutes==15);
    else if(mode>=CHOICE)assert(count==24 && !strcmp(choices[0].name,"Original genre 01"));
}
int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
    setup(HOME);assert(rows.selected==0 && !current.name[0]);
    measure_end();
    first_picture_capture();
    return 0;
#endif
    if(argc==4) {
        for(int mode=0;mode<MODES;mode++)if(!strcmp(argv[1],names[mode])) {
            setup(mode);measure_begin();redraw();measure_end();verify(mode);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=0;mode<MODES;mode++) {
        setup(mode);redraw();verify(mode);memcpy(saved,kit_canvas(),sizeof(saved));
        if(mode>=CHOICE)choice_picture("GENRE",&rows);else home_picture(&rows);
        verify(mode);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("Radio %dx%d: four ordinary home/choice moves, exact raster/state\n",KIT_W,KIT_H);
    return 0;
}
