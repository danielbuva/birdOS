/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Screen Colors list rendering, in-memory settings only. No panel
 * register, screen_open/show/save or device activity. */
#define main screen_program_main
#include "../../../apps/screen/screen.c"
#undef main
#include <assert.h>

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
enum {MOVE,WRAP,CLAMP,MODES};
static const char *const names[]={"move","wrap","clamp"};
static struct screen before;
static int expected;
static void prepare(int mode,bool choices)
{
    kit_open_inside(wait_one,NULL);
    refused=false;screen=(struct screen){0};
    if(choices)screen=(struct screen){{2,1,4,2,1}};
    before=screen;
    list=(struct kit_list){.count=SETTINGS,.label=label,.value=value,
                           .selected=mode==MOVE?0:SETTINGS-1};
    draw(NULL);
    expected=mode==MOVE?1:mode==WRAP?0:SETTINGS-1;
}
static void redraw(int mode)
{
    assert(kit_list_event(&list,(struct kit_event){mode==CLAMP?KIT_REPEAT:KIT_PRESS,KIT_DOWN}));
}
static void verify(void)
{
    assert(list.selected==expected && !memcmp(&screen,&before,sizeof(screen)));
}
int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
    prepare(MOVE,true);assert(list.selected==0 && !memcmp(&screen,&before,sizeof(screen)));
    measure_end();
    first_picture_capture();
    return 0;
#endif
    if(argc==4) {
        for(int mode=0;mode<MODES;mode++)if(!strcmp(argv[1],names[mode])) {
            prepare(mode,true);measure_begin();redraw(mode);measure_end();verify();
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=0;mode<MODES;mode++)for(int choices=0;choices<2;choices++) {
        prepare(mode,choices!=0);redraw(mode);verify();memcpy(saved,kit_canvas(),sizeof(saved));
        draw(NULL);verify();assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    printf("Screen %dx%d: six ordinary list moves, exact raster and unchanged choices\n",KIT_W,KIT_H);
    return 0;
}
