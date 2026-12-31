/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Guide bitmap viewport; original synthetic pixels, no decoder. */
#include "../../../apps/guide/guide.c"
#include <assert.h>

void fixture_kit_lazy(void);
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#ifdef GUIDE_REDRAW_COUNT
void __real_kit_fill(int x,int y,int w,int h,uint32_t color);
static uint64_t paper_area;
void __wrap_kit_fill(int x,int y,int w,int h,uint32_t color) {
    if(color==PAPER)paper_area+=(uint64_t)w*h;
    __real_kit_fill(x,y,w,h,color);
}
#endif
static uint32_t pattern(int x,int y) {
    return 0x00400000U | ((uint32_t)(y%17) << 10) | (uint32_t)x;
}
static struct pages p;
static const char *const title="Original illustrated guide.pdf", *const note="B BACK";
static void original(int w,int h,int x,int y)
{
    free(p.pixels);
    p=(struct pages){.count=30,.page=12,.width=w,.height=h,.x=x,.y=y};
    p.pixels=malloc((size_t)w*h*4);assert(p.pixels);
    /* Reuse 17 distinct original rows so unmeasured guest setup stays
     * below the existing whole-process trace limit. */
    for(int row=0;row<h;row++) {
        uint32_t *to=p.pixels+(size_t)row*w;
        if(row<17)for(int col=0;col<w;col++)to[col]=pattern(col,row);
        else memcpy(to,p.pixels+(size_t)(row%17)*w,(size_t)w*4);
    }
    pages_clamp(&p);
}
static void reference(void)
{
    /* The original full clear, with the same copy and shared footer. */
    kit_fill(0,0,KIT_W,KIT_H,PAPER);
    int left=p.width<KIT_W?(KIT_W-p.width)/2:0;
    int top=p.height<VIEW?(VIEW-p.height)/2:0;
    int width=p.width<KIT_W?p.width:KIT_W;
    int height=p.height-p.y<VIEW?p.height-p.y:VIEW;
    uint32_t *pixels=kit_rows(top,height);assert(pixels);
    for(int row=0;row<height;row++)
        memcpy(pixels+row*KIT_W+left,p.pixels+(size_t)(p.y+row)*p.width+p.x,(size_t)width*4);
    kit_changed(left,top,width,height);
    pages_footer(&p,title,note);
}
static void setup(int kind,bool lazy)
{
    kit_open_inside(wait_one,NULL);
    if(lazy)fixture_kit_lazy();
    /* Previous page fills the viewport: all pixels must be refreshed. */
    original(KIT_W+36,VIEW+58,0,0);
    pages_draw(&p,title,note);
    if(kind==0)original(KIT_W+36,VIEW+58,20,22);
    if(kind==1)original(KIT_W/2+1,VIEW+58,0,29);
    if(kind==2)original(KIT_W+36,VIEW/2+1,18,0);
    if(kind==3)original(65,41,0,0);
#ifdef GUIDE_REDRAW_COUNT
    paper_area=0;
#endif
}
static void verify(void)
{
    int width=p.width<KIT_W?p.width:KIT_W, height=p.height<VIEW?p.height:VIEW;
    int left=(KIT_W-width)/2,top=(VIEW-height)/2;
    uint32_t *canvas=kit_canvas();
    for(int y=0;y<VIEW;y++)for(int x=0;x<KIT_W;x++) {
        uint32_t want=PAPER;
        if(x>=left&&x<left+width&&y>=top&&y<top+height)
            want=pattern(p.x+x-left,p.y+y-top);
        assert(canvas[(size_t)y*KIT_W+x]==want);
    }
}
int main(int argc,char **argv)
{
    if(argc==4) {
        int kind=strstr(argv[1],"narrow")?1:strstr(argv[1],"short")?2:strstr(argv[1],"small")?3:0;
        setup(kind,strstr(argv[1],"lazy")!=NULL);
        measure_begin();
        if(!strcmp(argv[2],"new"))pages_draw(&p,title,note);
        else reference();
        measure_end();
        FILE *out=fopen(argv[3],"wb");assert(out);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        assert(!fclose(out));free(p.pixels);return 0;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int lazy=0;lazy<2;lazy++)for(int kind=0;kind<4;kind++) {
        setup(kind,lazy);reference();verify();
#ifdef GUIDE_REDRAW_COUNT
        assert(paper_area==(uint64_t)KIT_W*KIT_H);
#endif
        memcpy(saved,kit_canvas(),sizeof(saved));
        setup(kind,lazy);pages_draw(&p,title,note);verify();
#ifdef GUIDE_REDRAW_COUNT
        int height=p.height<VIEW?p.height:VIEW;
        int margins=p.width>=KIT_W ? VIEW-height : VIEW;
        assert(paper_area==(uint64_t)KIT_W*margins);
#endif
        assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    free(p.pixels);
    printf("Guide %dx%d: eight exact full frames, exposed/lazy; paper-band fill area verified\n",KIT_W,KIT_H);
    return 0;
}
