/* Actual viewer steady redraws on original synthetic in-memory pixels only.
 * No decoder, worker, file, real picture, settings write or device. */
#define main photos_program_main
#include "../../../apps/photos/photos.c"
#undef main
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("":::"memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("":::"memory");}
#ifdef KIT_FIRST_PICTURE_PIXELS
extern uint64_t kit_first_picture_pixels;
#endif
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
enum {FULL,PAN,LETTERBOX,WAITING,TILE,MODES};
static const char *const names[]={"full-fit","pan","letterbox","waiting","thumbnail"};
static struct picture *original,*zoomed;
static struct entry item;
static uint32_t pattern(int x,int y)
{return 0x610000U|((unsigned)(y%13)<<8)|(unsigned)(x%251);}
static void damage(void)
{
    int x,y,w,h;
    assert(kit_damage(&x,&y,&w,&h));
    assert(x==0 && y==0 && w==KIT_W && h==KIT_H);
}
static void pattern_rows(struct picture *p)
{
    for(int y=0;y<p->h;y++){
        uint32_t *row=p->pixel+(size_t)y*p->w;
        if(y<13)for(int x=0;x<p->w;x++)row[x]=pattern(x,y);
        else memcpy(row,p->pixel+(size_t)(y%13)*p->w,(size_t)p->w*4);
    }
}
static void setup(int mode)
{
    kit_open_inside(idle,NULL);
    if(mode==TILE){
        original=calloc(1,ROOM(31,21));assert(original);
        original->w=original->full_w=31;original->h=original->full_h=21;original->state=DONE;
        pattern_rows(original);
        item=(struct entry){.name="Original thumbnail",.fit=NOTHING,.thumb=0};
        entry=&item;count=1;chosen=top=0;thumb[0]=(struct place){.picture=original,.entry=0};
        zoomed=NULL;
        kit_canvas();kit_fill(0,0,KIT_W,KIT_H,0x254366);damage();
        return;
    }
    original=calloc(1,ROOM(KIT_W,KIT_H));assert(original);
    original->state=DONE;original->w=KIT_W;
    original->h=mode==LETTERBOX?KIT_H/2:KIT_H;
    original->full_w=original->w*2;original->full_h=original->h*2;
    pattern_rows(original);
    item=(struct entry){.name="Original synthetic photograph",.fit=0,.thumb=NOTHING};
    entry=&item;count=1;chosen=0;fit[0]=(struct place){.picture=original,.entry=0};
    level=0;middle_x=middle_y=32768;info=true;
    zoom[0].entry=NOTHING;zoomed=NULL;
    if(mode==PAN){
        zoomed=calloc(1,ROOM(2*KIT_W,2*KIT_H));assert(zoomed);
        zoomed->w=zoomed->full_w=2*KIT_W;zoomed->h=zoomed->full_h=2*KIT_H;zoomed->state=DONE;
        pattern_rows(zoomed);
        zoom[0]=(struct place){.picture=zoomed,.entry=0};
    }
    draw_picture();damage();
}
static void action(int mode)
{
    if(mode==TILE){draw_cell(0);return;}
    info=false;
    if(mode==PAN){level=1;middle_x=49152;middle_y=16384;}
    if(mode==WAITING)original->state=EMPTY;
    draw_picture();
}
static void verify(int mode,bool pixels)
{
    if(mode==TILE){
        assert(chosen==0 && top==0 && count==1 && item.thumb==0 && item.fit==NOTHING);
        int x,y,w,h;
        assert(kit_damage(&x,&y,&w,&h));
        assert(x==46 && y==GRID_Y-4 && w==CELL_W+8 && h==CELL_H+8);
        if(!pixels)return;
        int by=CELL_W/31<CELL_H/21?CELL_W/31:CELL_H/21;
        int iw=31*by,ih=21*by,ix=50+(CELL_W-iw)/2,iy=GRID_Y+(CELL_H-ih)/2;
        const uint32_t *canvas=kit_canvas();
        for(int yy=0;yy<KIT_H;yy++)for(int xx=0;xx<KIT_W;xx++){
            uint32_t expected=0x254366;
            if(xx>=46 && xx<50+CELL_W+4 && yy>=GRID_Y-4 && yy<GRID_Y+CELL_H+4)expected=KIT_ACTIVE;
            if(xx>=50 && xx<50+CELL_W && yy>=GRID_Y && yy<GRID_Y+CELL_H)expected=KIT_PANEL;
            if(xx>=ix && xx<ix+iw && yy>=iy && yy<iy+ih)expected=pattern((xx-ix)/by,(yy-iy)/by);
            assert(canvas[yy*KIT_W+xx]==expected);
        }
        return;
    }
    assert(chosen==0 && count==1 && !info && item.fit==0 && item.turn==0);
    damage();
    int x=0,y=0,w=0,h=0;
    bool valid=frame(&x,&y,&w,&h);
    assert(valid==(mode!=WAITING));
    if(mode==PAN)assert(level==1 && middle_x==49152 && middle_y==16384);
    else assert(level==0 && middle_x==32768 && middle_y==32768);
    if(mode==FULL || mode==PAN)assert(x<=0 && y<=0 && x+w>=KIT_W && y+h>=KIT_H);
    if(mode==LETTERBOX)assert(y>0 && y+h<KIT_H);
    if(!pixels)return;
    const struct picture *paint=mode==PAN?zoomed:original;
    const uint32_t *canvas=kit_canvas();
    for(int yy=0;yy<KIT_H;yy++)for(int xx=0;xx<KIT_W;xx++){
        uint32_t expected=0;
        if(valid && xx>=x && yy>=y && xx<x+w && yy<y+h)
            expected=pattern((int)((int64_t)(xx-x)*paint->w/w),(int)((int64_t)(yy-y)*paint->h/h));
        assert(canvas[yy*KIT_W+xx]==expected);
    }
}
#ifndef PHOTOS_VIEWER_REUSE
int main(int argc,char **argv)
{
    if(argc==4){
        for(int mode=0;mode<MODES;mode++)if(!strcmp(argv[1],names[mode])){
            setup(mode);measure_begin();action(mode);measure_end();verify(mode,false);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H && !fclose(out));
            free(zoomed);free(original);return 0;
        }
        return 2;
    }
    assert(argc==1);
    for(int mode=0;mode<MODES;mode++){
        setup(mode);
#ifdef KIT_FIRST_PICTURE_PIXELS
        kit_first_picture_pixels=0;
#endif
        action(mode);
#ifdef KIT_FIRST_PICTURE_PIXELS
        uint64_t writes=(uint64_t)KIT_W*KIT_H;
        if(KIT_NARROW && (mode==FULL || mode==PAN))writes=0;
        if(mode==TILE)writes=(uint64_t)(CELL_W+8)*(CELL_H+8)+(uint64_t)CELL_W*CELL_H;
        assert(kit_first_picture_pixels==writes);
#endif
        verify(mode,true);free(zoomed);free(original);
    }
    printf("Photos %dx%d: exact viewer pixels, state and full damage in five ordinary redraws\n",KIT_W,KIT_H);
    return 0;
}
#endif
