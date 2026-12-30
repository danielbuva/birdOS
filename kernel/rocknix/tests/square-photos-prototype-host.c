/* K2: original color swatches; no decoder, media, file or device operations. */
#define main photos_main
#include "../../../apps/photos/photos.c"
#undef main
#include <assert.h>
static struct kit_event done(int ms,void *data){
    (void)ms;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
static void capture(FILE *out){
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
}
static struct picture *swatch(uint32_t color){
    struct picture *p=calloc(1,ROOM(80,60));assert(p);
    p->state=DONE;p->w=p->full_w=80;p->h=p->full_h=60;
    for(int i=0;i<80*60;i++)p->pixel[i]=color;
    return p;
}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    static struct entry entries[24];
    static struct album example={"Example","ORIGINAL EXAMPLES",24};
    album=&example;album_count=1;entry=entries;count=24;
    for(int i=0;i<count;i++){
        entries[i]=(struct entry){"ORIGINAL SWATCH",i,NOTHING,0};
        thumb[i]=(struct place){.picture=swatch(0x223344U+(unsigned)i*0x040300U),.entry=i,.box_w=CELL_W,.box_h=CELL_H};
    }
    chosen=0;top=0;
    FILE *out=fopen(argv[1],"wb");assert(out);
    draw_grid();capture(out);
    int x,y,w,h;
    info=false;assert(frame(&x,&y,&w,&h));
    assert(w*60==h*80&&x==(KIT_W-w)/2&&y==(KIT_H-h)/2);
    draw_picture();capture(out);
    info=true;draw_picture();capture(out);
    for(int i=0;i<count;i++)free(thumb[i].picture);
    assert(!fclose(out));
    printf("cells=%d size=%dx%d fit=%d,%d,%d,%d\n",ACROSS*DOWN,CELL_W,CELL_H,x,y,w,h);
}
