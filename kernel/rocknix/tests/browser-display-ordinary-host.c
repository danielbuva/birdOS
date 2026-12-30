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
static struct layer note, ring;
static struct { int x, y, l, t, w, h; } target;
static bool in_panel;
static struct pixels *pixels(int w, int h, bool transparent)
{
    (void)transparent;
    assert(w > 0 && w <= W && h > 0 && h <= H);
    struct pixels *p = malloc(sizeof(*p));
    assert(p);
    p->at = calloc((size_t)w*h, sizeof(*p->at));
    assert(p->at);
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
#include "browser-display-fixture.h"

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
    layer_hide(&note);
    puts("browser display: three centered text surfaces, three bounded rings, panel hide");
    return 0;
}
