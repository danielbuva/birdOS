/* Actual viewer info-on routes, reusing the ordinary original picture fixture. */
#define PHOTOS_VIEWER_REUSE
#include "photos-viewer-redraw-host.c"

static const char *const routes[]={"info-fit","info-pan","info-letterbox","info-waiting"};
static void info_action(int mode)
{
    assert(info);
    if(mode==PAN){level=1;middle_x=49152;middle_y=16384;}
    if(mode==WAITING)original->state=EMPTY;
    draw_picture();
}
static void info_verify(int mode)
{
    assert(info && chosen==0 && count==1 && item.fit==0 && item.turn==0);
    damage();
    if(mode==PAN)assert(level==1 && middle_x==49152 && middle_y==16384);
    else assert(level==0 && middle_x==32768 && middle_y==32768);
}
static void reference(int mode)
{
    int x=0,y=0,w=0,h=0;
    kit_fill(0,0,KIT_W,KIT_H,0);
    if(frame(&x,&y,&w,&h))
        stretch(mode==PAN?zoomed:original,x,y,w,h,0,0,KIT_W,KIT_H);
    draw_info();
    damage();
}
static void release_picture(void)
{
    free(zoomed);free(original);
}
int main(int argc,char **argv)
{
    if(argc==4){
        for(int mode=FULL;mode<=WAITING;mode++)if(!strcmp(argv[1],routes[mode])){
            setup(mode);measure_begin();info_action(mode);measure_end();info_verify(mode);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H && !fclose(out));
            release_picture();return 0;
        }
        return 2;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=FULL;mode<=WAITING;mode++){
        setup(mode);info_action(mode);info_verify(mode);
        memcpy(saved,kit_canvas(),sizeof(saved));
        reference(mode);
        assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
        const int panel=KIT_NARROW?(kit_hint_width(viewer_help())>KIT_W?76:54):50;
        printf("%s %dx%d: exact full raster and damage, footer %d rows\n",routes[mode],KIT_W,KIT_H,panel);
        release_picture();
    }
    return 0;
}
