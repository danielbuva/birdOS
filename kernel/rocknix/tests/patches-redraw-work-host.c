/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Patches result and detail display. Fictional metadata only; no
 * patch scan, application, downloaded content or file access. */
#include "../../../apps/patches/patches.c"
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
enum {MOVE,DETAIL,DETAIL_QR,RETURN,MODES};
static const char *const names[]={"move","detail","detail-qr","return"};
static struct row original[10];
static struct kit_list rows;
static void setup(int mode)
{
    kit_open_inside(wait_one,NULL);
    memset(&p,0,sizeof(p));memset(original,0,sizeof(original));
    for(int i=0;i<10;i++) {
        snprintf(original[i].label,sizeof(original[i].label),"Original example %02d",i+1);
        snprintf(original[i].title,sizeof(original[i].title),"Original detail %02d",i+1);
        strcpy(original[i].value,"ORIGINAL");
        strcpy(original[i].about,"An original descriptive example for this display. No external content.");
    }
    if(mode==DETAIL_QR)strcpy(original[0].page,"example.invalid/original");
    p.rows=original;p.count=p.shown=10;
    rows=(struct kit_list){.label=label_of,.value=value_of,.scale=3,.count=p.shown};
    results_picture(&rows,NULL);
    if(mode==RETURN)assert(!details(&original[0]));
}
static void redraw(int mode)
{
    if(mode==MOVE)assert(kit_list_event(&rows,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    else if(mode==RETURN)results_picture(&rows,NULL);
    else assert(!details(&original[0]));
}
static void verify(int mode)
{
    assert(rows.selected==(mode==MOVE?1:0) && p.shown==10 && p.rows==original);
    assert(!strcmp(original[0].title,"Original detail 01") && !original[0].ask);
}
int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
    setup(MOVE);
    measure_end();
    assert(rows.selected==0 && p.shown==10 && p.rows==original);
    first_picture_capture();
    return 0;
#endif
    if(argc==4) {
        for(int m=0;m<MODES;m++)if(!strcmp(argv[1],names[m])) {
            setup(m);measure_begin();redraw(m);measure_end();verify(m);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int m=0;m<MODES;m++) {
        setup(m);redraw(m);verify(m);memcpy(saved,kit_canvas(),sizeof(saved));
        if(m==MOVE||m==RETURN)results_picture(&rows,NULL);else details_draw(&original[0]);
        verify(m);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("Patches %dx%d: four ordinary result/detail paths, exact raster/state\n",KIT_W,KIT_H);
    return 0;
}
