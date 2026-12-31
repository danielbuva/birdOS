/* SPDX-License-Identifier: GPL-2.0-or-later
 * Actual display-only browser helpers, fake surface sink and real kit canvas. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bird-kit.h"
#define W KIT_W
#define H KIT_H
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))

struct layer { int x, y, w, h; uint32_t *at; };
struct pixels { uint32_t *at; };
static struct layer note, ring, arrow;
static struct { int x, y, l, t, w, h; } target;
static bool in_panel, by_stick;
static double px, py;
static unsigned allocations, moves;
static struct pixels *pixels(int w, int h, bool transparent)
{
    (void)transparent;
    assert(w > 0 && w <= W && h > 0 && h <= H);
    struct pixels *p = malloc(sizeof(*p));
    assert(p);
    p->at = calloc((size_t)w*h, sizeof(*p->at));
    assert(p->at);
    allocations++;
    return p;
}
static void layer_hide(struct layer *l)
{
    free(l->at);
    *l = (struct layer){0};
}
static void layer_put(struct layer *l, int x, int y, int w, int h, struct pixels *p)
{
    assert(x >= 0 && y >= 0 && x + w <= W && y + h <= H);
    layer_hide(l);
    *l = (struct layer){x,y,w,h,p->at};
    free(p);
}
static void layer_move(struct layer *l, int x, int y)
{
    assert(x >= 0 && y >= 0 && x + l->w <= W && y + l->h <= H);
    if (l->x != x || l->y != y) moves++;
    l->x = x;
    l->y = y;
}
#ifdef KIT_FIRST_PICTURE_PIXELS
static uint64_t overlay_pixels;
static void *overlay_copy(void *to, const void *from, size_t bytes)
{
    assert(bytes % 4 == 0);
    overlay_pixels += bytes / 4;
    return memcpy(to, from, bytes);
}
#define memcpy overlay_copy
#endif
#include "../../../apps/browser/display.h"
#ifdef KIT_FIRST_PICTURE_PIXELS
#undef memcpy
#endif

#ifdef BIRD_FIRST_PICTURE
#include "first-picture-fixture.h"
static struct kit_event idle(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    first_picture_begin(argv[1]);
    kit_open_inside(idle, NULL);
    draw_words(&note, H-42, "ORIGINAL READING VIEW");
    measure_end();
    assert(note.w == kit_text_width("ORIGINAL READING VIEW", 2)+24 &&
           note.h == 30 && note.x == (W-note.w)/2 && note.y == H-42 &&
           allocations == 1);
    /* Outside measurement, compose the real produced layer into a
     * deterministic blank reference canvas for exact raster checks. */
    memset(kit_canvas(), 0, (size_t)W*H*4);
    for (int y=0; y<note.h; y++)
        memcpy(kit_canvas()+(note.y+y)*W+note.x, note.at+y*note.w, (size_t)note.w*4);
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    assert(overlay_pixels == (uint64_t)note.w*note.h);
    printf("direct_pixels=%llu\n", (unsigned long long)overlay_pixels);
#endif
    layer_hide(&note);
    return 0;
}
#elif defined(BIRD_ARROW_REDRAW)
/* Q9: actual cached arrow move against a forced fresh buffer. */
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
static struct kit_event idle(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}
int main(int argc, char **argv)
{
    assert(argc == 4);
    kit_open_inside(idle,NULL);
    by_stick=true; px=100; py=80;
    draw_arrow();
    assert(allocations==1 && arrow.w==26 && arrow.h==26);
    if(!strcmp(argv[1],"right"))px+=40;
    else if(!strcmp(argv[1],"down"))py+=40;
    else {assert(!strcmp(argv[1],"diagonal"));px+=40;py+=40;}
    bool fresh=!strcmp(argv[2],"old");
    assert(fresh || !strcmp(argv[2],"new"));
    measure_begin();
    if(fresh)layer_hide(&arrow);
    draw_arrow();
    measure_end();
    assert(arrow.x==(int)px && arrow.y==(int)py && arrow.w==26 && arrow.h==26);
    assert(allocations==(fresh?2U:1U) && moves==(fresh?0U:1U));
    uint32_t saved[26*26];
    memcpy(saved,arrow.at,sizeof(saved));
    layer_hide(&arrow);draw_arrow();
    assert(!memcmp(saved,arrow.at,sizeof(saved)));
    memset(kit_canvas(),0,(size_t)W*H*4);
    for(int y=0;y<arrow.h;y++)
        memcpy(kit_canvas()+(arrow.y+y)*W+arrow.x,saved+y*arrow.w,(size_t)arrow.w*4);
    FILE *f=fopen(argv[3],"wb");assert(f);
    assert(fwrite(kit_canvas(),4,(size_t)W*H,f)==(size_t)W*H && !fclose(f));
    layer_hide(&arrow);
    return 0;
}
#else
int main(void)
{
    const char *words[] = {"READY", "PAGE ZOOM 150%", "ORIGINAL READING VIEW"};
    for (unsigned i=0;i<sizeof(words)/sizeof(*words);i++) {
        draw_words(&note,H-42,words[i]);
        int width=kit_text_width(words[i],2)+24;
        assert(note.w==width && note.h==30 && note.x==(W-width)/2 && note.y==H-42);
        unsigned ink=0;
        for(int y=0;y<note.h;y++)
            for(int x=0;x<note.w;x++) ink+=note.at[y*note.w+x]!=KIT_BAR;
        assert(ink>0 && note.at[0]==KIT_BAR);
    }
    target.l=100; target.t=100; target.w=140; target.h=60;
    draw_ring();
    assert(ring.x==96 && ring.y==96 && ring.w==148 && ring.h==68);
    assert(ring.at[0]==0xff000000 && ring.at[ring.w+1]==(0xff000000|KIT_ACTIVE));
    assert(ring.at[4*ring.w+4]==0xa0000000 && ring.at[10*ring.w+10]==0);
    target.l=1;target.t=2; target.w=25;target.h=30;
    draw_ring();
    assert(ring.x==0 && ring.y==0 && ring.w==30 && ring.h==36);
    target.l=W-26;target.t=H-30;target.w=24;target.h=28;
    draw_ring();
    assert(ring.x==W-30 && ring.y==H-34 && ring.w==30 && ring.h==34);
    in_panel=true;draw_ring();assert(!ring.at && !ring.w);
    in_panel=false;
    px=100.5; py=80.5;
    by_stick=true;
    unsigned before=allocations;
    draw_arrow();
    assert(arrow.x==100 && arrow.y==80 && arrow.w==26 && arrow.h==26);
    assert(allocations==before+1 && arrow.at[0]==0xff000000 && arrow.at[25]==0);
    assert(arrow.at[10*26+3]==(0xff000000|KIT_ACTIVE) && arrow.at[25*26]==0);
    uint32_t shape[26*26];
    memcpy(shape,arrow.at,sizeof(shape));
    uint32_t *first=arrow.at;
    px=140; py=120;
    draw_arrow();
    assert(arrow.x==140 && arrow.y==120 && arrow.at==first && moves==1);
    assert(allocations==before+1 && !memcmp(shape,arrow.at,sizeof(shape)));
    in_panel=true;
    draw_arrow();
    assert(!arrow.at && !arrow.w);
    in_panel=false;
    draw_arrow();
    assert(allocations==before+2 && !memcmp(shape,arrow.at,sizeof(shape)));
    by_stick=false;
    draw_arrow();
    assert(!arrow.at && !arrow.w);
    layer_hide(&note);
    puts("browser display: three centered text surfaces, three bounded rings, and pointer create/move/hide/redraw");
    return 0;
}
#endif
