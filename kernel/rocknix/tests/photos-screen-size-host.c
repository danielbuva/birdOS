/* Original in-memory color swatches, no decode, playback, worker or file action. */
#define main photos_program_main
#include "../../../apps/photos/photos.c"
#undef main
#include "screen-text-audit.h"
static FILE *out;
static int audit_state;
static void capture(void) {
    screen_text_report("photos",audit_state++);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;capture();return (struct kit_event){KIT_QUIT,0};
}
/* An independent full hint reference at an unclipped y. Compare each
 * actual non-background button/glyph pixel, not a clipped 720 tally. */
static void check_viewer_hint(void) {
#if KIT_NARROW
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof(saved));
    const char *help=viewer_help();
    int actual_y=KIT_H-24,ref_y=100;
    kit_fill(0,0,KIT_W,KIT_H,KIT_PANEL);
    if(kit_hint_width(help)>KIT_W){
        actual_y=KIT_H-49;
        if(!kit_hint_two_lines(0,KIT_W,ref_y,KIT_QUIET,KIT_PANEL,help))exit(7);
    }else kit_hint_center(0,KIT_W,ref_y,KIT_QUIET,KIT_PANEL,help);
    unsigned expected=0;
    for(int y=ref_y-8;y<ref_y+52;y++)for(int x=0;x<KIT_W;x++){
        uint32_t p=kit_canvas()[y*KIT_W+x];
        if(p==KIT_PANEL)continue;
        int dy=actual_y+y-ref_y;
        if(dy<0||dy>=KIT_H||saved[dy*KIT_W+x]!=p){
            fprintf(stderr,"viewer hint ink differs at %d,%d\n",x,dy);exit(8);
        }
        expected++;
    }
    if(!expected)exit(9);
    memcpy(kit_canvas(),saved,sizeof(saved));
#endif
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
    screen_text_frame("photos grid");draw_grid();capture();
    chosen=0;screen_text_frame("photos view");draw_picture();capture();check_viewer_hint();
    level=1;middle_x=middle_y=32768;zoom[0].entry=NOTHING;screen_text_frame("photos zoom");draw_picture();capture();check_viewer_hint();
    screen_text_frame("photos empty");nothing();
    example.title="Original album with a long descriptive name and a second part that needs room in the heading";
    entries[0].name="Original picture with a long descriptive file name and a second part that needs room in the footer.png";
    screen_text_frame("photos long album");draw_grid();screen_text_report("photos",audit_state++);
    screen_text_frame("photos long file");draw_picture();screen_text_report("photos",audit_state++);check_viewer_hint();
    for(int i=0;i<count;i++)free(thumb[i].picture);
    return fclose(out)!=0;
}
