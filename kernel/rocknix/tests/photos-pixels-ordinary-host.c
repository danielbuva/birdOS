/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Photos scaling and geometry with an original pixel pattern. */
#define main photos_program_main
#include "../../../apps/photos/photos.c"
#undef main
#include <assert.h>

static struct kit_event wait_one(int limit,void *data)
{
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}

static void scale(const struct picture *p,int x,int y,int w,int h,int left,int up,int right,int down)
{
    kit_fill(0,0,KIT_W,KIT_H,0x112233);
    stretch(p,x,y,w,h,left,up,right,down);
    for(int row=0;row<KIT_H;row++) for(int col=0;col<KIT_W;col++) {
        uint32_t expected=0x112233;
        if(col>=left && col<right && row>=up && row<down && col>=x && col<x+w && row>=y && row<y+h)
            expected=p->pixel[(int64_t)(row-y)*p->h/h*p->w+(int64_t)(col-x)*p->w/w];
        assert(kit_canvas()[row*KIT_W+col]==expected);
    }
}

static void geometry(int x,int y,int w,int h)
{
    int ax,ay,aw,ah;
    assert(frame(&ax,&ay,&aw,&ah));
    assert(ax==x && ay==y && aw==w && ah==h);
}

int main(void)
{
    kit_open_inside(wait_one,NULL);
    struct picture *p=calloc(1,ROOM(17,13));
    assert(p);
    p->state=DONE; p->w=17; p->h=13;
    for(int y=0;y<13;y++) for(int x=0;x<17;x++) p->pixel[y*17+x]=0x440000U|((uint32_t)y<<8)|(uint32_t)x;
    scale(p,30,40,17,13,0,0,KIT_W,KIT_H);
    scale(p,30,40,51,39,0,0,KIT_W,KIT_H);
    scale(p,30,40,9,7,0,0,KIT_W,KIT_H);
    scale(p,30,40,29,21,33,44,57,60);
    scale(p,-4,-3,29,21,0,0,KIT_W,KIT_H);

    struct entry e={.name="Original pattern",.thumb=NOTHING,.fit=0};
    entry=&e; count=1; chosen=0; fit[0]=(struct place){.picture=p,.entry=0};
    p->full_w=80;p->full_h=60;level=0;
    if(KIT_H==720) geometry(0,90,720,540);
    else geometry((KIT_W-640)/2,0,640,480);
    p->full_w=1200;p->full_h=400;
    int wide_h=KIT_W/3;
    geometry(0,(KIT_H-wide_h)/2,KIT_W,wide_h);
    p->full_w=400;p->full_h=1200;
    geometry((KIT_W-KIT_H/3)/2,0,KIT_H/3,KIT_H);
    p->full_w=1200;p->full_h=400;level=1;
    middle_x=middle_y=32768;
    geometry(-KIT_W/2,(KIT_H-2*wide_h)/2,2*KIT_W,2*wide_h);
    middle_x=0;geometry(0,(KIT_H-2*wide_h)/2,2*KIT_W,2*wide_h);
    middle_x=65536;geometry(-KIT_W,(KIT_H-2*wide_h)/2,2*KIT_W,2*wide_h);
    free(p);
    printf("Photos %dx%d: five exact scale/crop images, six aspect and pan placements\n",KIT_W,KIT_H);
    return 0;
}
