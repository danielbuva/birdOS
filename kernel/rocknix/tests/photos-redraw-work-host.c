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
#ifdef PHOTOS_FRESH_GRID_REFERENCE
/* The in-memory lazy-row fixture uses the actual kit implementation. */
void fixture_kit_lazy(void);
extern uint64_t kit_first_picture_pixels;

static void old_grid(void)
{
    kit_page("");grid_title_text();
    for(int i=0;i<ACROSS*DOWN;i++)draw_cell(top*ACROSS+i);
    kit_help("A VIEW   L1 R1 PAGE   START SLIDESHOW   B BACK");
}

static void grid_damage(void)
{
    int x,y,w,h;
    assert(kit_damage(&x,&y,&w,&h) && !x && !y && w==KIT_W && h==KIT_H);
}

static void fresh_grid_reference(void)
{
    static uint32_t saved[KIT_W*KIT_H];
    struct picture *p=calloc(1,ROOM(31,21));assert(p);
    p->w=p->full_w=31;p->h=p->full_h=21;p->state=DONE;
    for(int y=0;y<p->h;y++)for(int x=0;x<p->w;x++)
        p->pixel[y*p->w+x]=0x420000U|((unsigned)y<<8)|(unsigned)x;
    unsigned checks=0;
    for(int lazy=0;lazy<2;lazy++)for(int populated=0;populated<2;populated++)
        for(int page=0;page<2;page++) {
            prepare(false,page?ACROSS+1:0);top=page;
            if(populated) {
                entries[ACROSS].thumb=0;thumb[0]=(struct place){.picture=p,.entry=ACROSS};
            }
            /* Reopening preserves the pointer acquired by the comparison
             * below. Select the same backing for both draws, even on the
             * first iteration when no canvas pointer has escaped yet. */
            if(lazy)fixture_kit_lazy();else (void)kit_canvas();
            grid_damage();kit_first_picture_pixels=0;
            old_grid();
            uint64_t before=kit_first_picture_pixels;
            grid_damage();memcpy(saved,kit_canvas(),sizeof(saved));
            kit_open_inside(wait_one,NULL);
            if(lazy)fixture_kit_lazy();else (void)kit_canvas();
            grid_damage();kit_first_picture_pixels=0;
            draw_grid();
            uint64_t after=kit_first_picture_pixels;
            grid_damage();assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
            assert(after<=before && top==page && chosen==(page?ACROSS+1:0));
            printf("fresh grid lazy=%d preview=%d page=%d shared writes %llu -> %llu\n",
                lazy,populated,page,(unsigned long long)before,(unsigned long long)after);
            checks++;
        }
    free(p);thumb[0]=(struct place){.entry=NOTHING};
    printf("PASS %u fresh-grid reference comparisons\n",checks);
}
#endif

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
#ifdef PHOTOS_FRESH_GRID_REFERENCE
    fresh_grid_reference();
#endif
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
