/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual TV group list input loop, original in-memory names and counts only. */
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
#define main tv_program_main
#define kit_wait_press wait_fixture
#include "../../../apps/tv/app.c"
#undef main
#undef kit_wait_press

enum {GROUPS=24,STRIDE=40,MOVE,SCROLL};
static struct tv_group group[GROUPS+1];
static char text[GROUPS*STRIDE];
static int before,waits;
static struct kit_event wait_fixture(int timeout)
{
    assert(timeout==-1);
#ifdef BIRD_FIRST_PICTURE
    measure_end();
    waits++;
    first_picture_capture();
    return (struct kit_event){KIT_PRESS,KIT_B};
#endif
    int step=waits++;
    if(step<before)return (struct kit_event){KIT_PRESS,KIT_DOWN};
    if(step==before) {
        measure_begin();
        return (struct kit_event){KIT_PRESS,KIT_DOWN};
    }
    measure_end();return (struct kit_event){KIT_PRESS,KIT_B};
}
static void setup(void)
{
    kit_open_inside(wait_one,NULL);
    memset(&list,0,sizeof(list));
    for(int i=0;i<GROUPS;i++) {
        int n=snprintf(text+i*STRIDE,STRIDE,"Original group %02d",i+1);
        assert(n>0 && n<STRIDE);
        group[i+1]=(struct tv_group){{.at=i*STRIDE,.n=n},i+3};
    }
    list.text=text;list.size=sizeof(text);list.group=group;list.groups=GROUPS;
}
static int run_case(int mode)
{
    setup();
    struct kit_list probe={.label=group_label,.value=group_value,.count=list.groups};
    kit_page("TV / GROUPS");kit_list_draw(&probe);
    before=mode==SCROLL?probe.rows-1:0;waits=0;
    assert(group_list() && waits==before+2);
    assert(list.groups==GROUPS && group[1].channels==3 && !strcmp(group_label(NULL,0),"Original group 01"));
    return before+1;
}
static void reference(int selected)
{
    struct kit_list rows={.label=group_label,.value=group_value,.count=list.groups,.selected=selected};
    kit_page("TV / GROUPS");kit_list_draw(&rows);kit_help("A OPEN   B BACK");
    assert(rows.selected==selected);
}
int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    waits=0;
    first_picture_begin(argv[1]);
    setup();
    assert(group_list() && waits==1 && list.groups==GROUPS);
    return 0;
#endif
    if(argc==4) {
        run_case(!strcmp(argv[1],"scroll")?SCROLL:MOVE);
        FILE *out=fopen(argv[3],"wb");assert(out);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        assert(!fclose(out));return 0;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=MOVE;mode<=SCROLL;mode++) {
        int selected=run_case(mode);memcpy(saved,kit_canvas(),sizeof(saved));
        reference(selected);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("TV %dx%d: two actual group presses and exact group raster/counts\n",KIT_W,KIT_H);
    return 0;
}
