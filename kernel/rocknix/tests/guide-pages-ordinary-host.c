/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Guide page viewer, original in-memory bitmap, no document decoder. */
#include "../../../apps/guide/guide.c"
#include <assert.h>

static struct kit_event wait_one(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT,0};
}

static uint32_t pattern(int x,int y)
{
    return 0x00400000U | ((uint32_t)y << 10) | (uint32_t)x;
}

static void original(struct pages *p,int width,int height)
{
    free(p->pixels);
    p->width=width; p->height=height; p->x=p->y=0;
    p->pixels=malloc((size_t)width*height*4);
    assert(p->pixels);
    for(int y=0;y<height;y++) for(int x=0;x<width;x++)
        p->pixels[(size_t)y*width+x]=pattern(x,y);
}

static void verify(struct pages *p,int x,int y,int margin_x,int margin_y,int width,int height)
{
    assert(p->x==x && p->y==y);
    pages_draw(p,"Original Guide.pdf","B BACK");
    for(int row=0;row<VIEW;row++) for(int col=0;col<KIT_W;col++) {
        uint32_t expected=PAPER;
        if(row>=margin_y && row<margin_y+height && col>=margin_x && col<margin_x+width)
            expected=pattern(x+col-margin_x,y+row-margin_y);
        assert(kit_canvas()[(size_t)row*KIT_W+col]==expected);
    }
    assert(kit_canvas()[(KIT_H-1)*KIT_W]==KIT_BAR);
}

int main(void)
{
    kit_open_inside(wait_one,NULL);
    struct pages p={.count=3,.page=1};
    original(&p,64,40);
    pages_clamp(&p);
    verify(&p,0,0,(KIT_W-64)/2,(VIEW-40)/2,64,40);
    original(&p,KIT_W+36,VIEW+58);
    p.x=20; p.y=22; pages_clamp(&p);
    verify(&p,20,22,0,0,KIT_W,VIEW);
    p.x+=KIT_W; p.y+=VIEW; pages_clamp(&p);
    verify(&p,36,58,0,0,KIT_W,VIEW);
    p.x-=KIT_W; p.y-=VIEW; pages_clamp(&p);
    verify(&p,0,0,0,0,KIT_W,VIEW);
    for(int zoom=0;zoom<3;zoom++) assert(search_row(720,zoom)==zoom_width[zoom]-40);
    free(p.pixels);
    printf("Guide %dx%d: four exact page viewports, %d body pixels, three zoom rows\n",KIT_W,KIT_H,4*VIEW*KIT_W);
    return 0;
}
