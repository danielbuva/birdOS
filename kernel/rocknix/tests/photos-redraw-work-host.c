/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Photos grid painting, original blank thumbnail positions in memory.
 * No worker, scheduler, decoder, files, or actual images. */
#define main photos_program_main
#include "../../../apps/photos/photos.c"
#undef main
#include <assert.h>

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static struct entry entries[40];
static struct album original={"Original folder","Original album",40};
static void prepare(bool long_title,int selected)
{
    kit_open_inside(wait_one,NULL);
    original.title=long_title?"Original album with a long descriptive name and a second part that needs room in the heading":"Original album";
    album=&original;album_count=1;entry=entries;count=40;chosen=selected;
    for(int i=0;i<count;i++)entries[i]=(struct entry){"Original empty preview",NOTHING,NOTHING,0};
    top=0;draw_grid();
}
static void reference(void)
{
    /* Original full grid route cleared the heading twice. */
    kit_page("");grid_title();
    for(int i=0;i<ACROSS*DOWN;i++)draw_cell(top*ACROSS+i);
    kit_help("A VIEW   L1 R1 PAGE   START SLIDESHOW   B BACK");
}
static void changed(bool optimized)
{
    top=1;chosen=ACROSS;
    if(optimized)draw_grid();else reference();
}
int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
    prepare(false,0);
    measure_end();
    assert(chosen==0 && count==40);
    first_picture_capture();
    return 0;
#endif
    if(argc==4) {
        prepare(!strcmp(argv[1],"long"),0);
        measure_begin();changed(!strcmp(argv[2],"new"));measure_end();
        assert(top==1 && chosen==ACROSS);
        FILE *out=fopen(argv[3],"wb");assert(out);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        assert(!fclose(out));return 0;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int title=0;title<2;title++) {
        prepare(title!=0,0);changed(false);memcpy(saved,kit_canvas(),sizeof(saved));
        prepare(title!=0,0);changed(true);
        assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
        /* An ordinary same-page title change still clears its old counter. */
        for(int n=8;n<=10;n++) {
            chosen=n;grid_title();memcpy(saved,kit_canvas(),sizeof(saved));
            grid_title();assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
            assert(chosen==n && top==1);
        }
    }
    printf("Photos %dx%d: two exact grid redraws and six counter comparisons\n",KIT_W,KIT_H);
    return 0;
}
