/* SPDX-License-Identifier: GPL-2.0-or-later
 * M3 test prototype: replay actual plain-menu rectangle/glyph spans directly
 * into an upright or quarter-turned in-memory canvas. Not a production path. */
#include <assert.h>
#include <stdint.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct m3_rect { int x,y,w,h; uint32_t value; };
static struct m3_rect trace[30000];
static unsigned count;
static int recording;
static void m3_record(int x,int y,int w,int h,uint32_t value)
{
    if (recording) {
        assert(count < sizeof(trace)/sizeof(trace[0]));
        trace[count++] = (struct m3_rect){x,y,w,h,value};
    }
}
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#undef timespec
#undef pollfd

enum { W=RG34XX_FB_WIDTH,H=RG34XX_FB_HEIGHT, PIXELS=W*H };
static _Alignas(16) uint32_t up[PIXELS], cw[PIXELS], ccw[PIXELS], baseline[PIXELS];
struct work { uint64_t stores, spans; };

/* The production fill helper is used unchanged after choosing the
 * destination rectangle. A rotated rectangle is still a rectangle. */
static struct work replay(uint32_t *target,int turn)
{
    struct work total={0,0};
    for(unsigned i=0;i<count;i++){
        struct m3_rect r=trace[i];
        int x1=r.x<0?0:r.x, y1=r.y<0?0:r.y;
        int x2=r.x+r.w>W?W:r.x+r.w, y2=r.y+r.h>H?H:r.y+r.h;
        if(x2<=x1||y2<=y1)continue;
        int x=x1,y=y1,w=x2-x1,h=y2-y1,pitch=W;
        if(turn==1){x=H-y2;y=x1;w=y2-y1;h=x2-x1;pitch=H;}
        if(turn==-1){x=y1;y=W-x2;w=y2-y1;h=x2-x1;pitch=H;}
        total.stores+=(uint64_t)w*h;
        total.spans+=h;
        for(int row=0;row<h;row++)
            rg34xx_fill_span(target+(y+row)*pitch+x,(u32)w,r.value);
    }
    return total;
}

static void exact(void)
{
    struct work u=replay(up,0), a=replay(cw,1), b=replay(ccw,-1);
    assert(!memcmp(up,baseline,sizeof(up)));
    assert(u.stores==a.stores&&u.stores==b.stores);
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        assert(cw[x*H+H-1-y]==baseline[y*W+x]);
        assert(ccw[(W-1-x)*H+y]==baseline[y*W+x]);
    }
    printf("rectangles=%u stores=%llu spans=%llu/%llu/%llu bytes=%llu\n",
           count,(unsigned long long)u.stores,(unsigned long long)u.spans,
           (unsigned long long)a.spans,(unsigned long long)b.spans,
           (unsigned long long)u.stores*sizeof(uint32_t));
}

static uint64_t ns(void)
{
    struct timespec t;
    assert(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t));
    return (uint64_t)t.tv_sec*1000000000U+t.tv_nsec;
}
static int cmp(const void *a,const void *b)
{
    uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;
    return (x>y)-(x<y);
}
static void measure(void)
{
    uint64_t times[3][15];
    uint32_t *const targets[]={up,cw,ccw};
    const int turns[]={0,1,-1};
    for(unsigned i=0;i<15;i++)
        for(unsigned j=0;j<3;j++){
            unsigned k=(i+j)%3;
            uint64_t start=ns();
            for(unsigned n=0;n<20;n++) (void)replay(targets[k],turns[k]);
            times[k][i]=ns()-start;
        }
    for(unsigned k=0;k<3;k++)qsort(times[k],15,sizeof(uint64_t),cmp);
    printf("host CPU median microseconds per replay upright/CW/CCW %.3f/%.3f/%.3f\n",
           times[0][7]/20000.0,times[1][7]/20000.0,times[2][7]/20000.0);
}

int main(int argc,char **argv)
{
    assert(argc==2&&W==640&&H==480);
    film_root=argv[1];
    fb=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=catalog_load_result=1;
    battery_percent=64;
    const u32 pages[]={MENU_NODE_MANAGE,MENU_NODE_MANAGE_GAMES,
                      MENU_NODE_MANAGE_BATTERY,MENU_NODE_MANAGE_SCREEN};
    for(unsigned i=0;i<sizeof(pages)/sizeof(*pages);i++){
        (void)go_to_menu_page(pages[i],pages[i]);
        assert(view==VIEW_MENU&&menu_page==pages[i]&&menu_row_count);
        struct launcher_palette pal;
        load_launcher_palette(&pal);
        count=0;
        recording=1;
        rectangle(0,0,W,H,pal.background);
        draw_content_rows(&pal,0,MENU_PAGE_ROWS);
        recording=0;
        memcpy(baseline,film_screen,sizeof(baseline));
        printf("%s ",menu_node[pages[i]].label);
        exact();
        measure();
    }
    puts("M3 experimental plain-menu contents only; neither full chrome nor device latency");
    return 0;
}
