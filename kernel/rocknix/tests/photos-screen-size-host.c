/* Original in-memory color swatches, no decode, playback, worker or file action. */
#define main photos_program_main
#include "../../../apps/photos/photos.c"
#undef main
static FILE *out;
static void capture(void) {
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;capture();return (struct kit_event){KIT_QUIT,0};
}
static struct picture *swatch(uint32_t color) {
    struct picture *p=calloc(1,ROOM(80,60));
    if(!p)exit(2);
    p->state=DONE;p->w=p->full_w=80;p->h=p->full_h=60;
    for(int i=0;i<80*60;i++)p->pixel[i]=color;
    return p;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    static struct entry entries[12];
    static struct album example={"Example","ORIGINAL EXAMPLES",12};
    album=&example;album_count=1;entry=entries;count=12;chosen=11;
    for(int i=0;i<count;i++){
        entries[i]=(struct entry){"ORIGINAL SWATCH",i,NOTHING,0};
        thumb[i]=(struct place){.picture=swatch(0x223344U+(unsigned)i*0x080400U),.entry=i,.box_w=CELL_W,.box_h=CELL_H};
    }
    draw_grid();capture();
    chosen=0;draw_picture();capture();
    level=1;middle_x=middle_y=32768;zoom[0].entry=NOTHING;draw_picture();capture();
    nothing();
    for(int i=0;i<count;i++)free(thumb[i].picture);
    return fclose(out)!=0;
}
