/* Actual plain quick panel, reading only fictional numbers and status files
 * in the film's private root. No actions or settings writes. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include "screen-text-audit.h"
#include <assert.h>
int main(int argc,char **argv){
    if(argc<2||argc>3)return 2;
    FILE *raster=argc==3?fopen(argv[2],"wb"):NULL;
    if(argc==3)assert(raster);
    film_root=argv[1];fb=film_screen;saver_display=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=1;battery_percent=100;
    quick_light_max=100;
    menu_dim_light_fd=(int)fixed_open("/original-brightness",O_RDONLY);
    if(menu_dim_light_fd<0)return 3;
    memcpy(quick_row,quick_offer,sizeof(quick_offer));
    unsigned frames=0,runs=0,findings=0;
    for(unsigned l=0;l<menu_setting[SETTING_LANGUAGE].count;l++){
        if(!use_language(l))return 4;
        for(int mode=0;mode<3;mode++){
            quick_playing=mode!=0;quick_paused=mode==2;
            strcpy(quick_song,mode==2?"ORIGINAL LONG TRACK NAM":"ORIGINAL TRACK");
            quick_count=mode?sizeof(quick_offer):sizeof(quick_offer)-1;
            struct quick_style style;
            quick_style_now(&style);
            int height=16+style.title_h+(int)quick_count*style.row_h+style.foot_h;
            int left=(RG34XX_FB_WIDTH-style.width)/2,top=(RG34XX_FB_HEIGHT-height)/2;
            for(quick_at=0;quick_at<quick_count;quick_at++){
                screen_text_frame("quick panel");
                screen_text_box(left,top,style.width,height);
                if(raster)memset(film_screen,0,sizeof(film_screen));
                quick_draw(1);
                if(raster){
                    int rect[]={left,top,style.width,height};
                    assert(fwrite(rect,1,sizeof(rect),raster)==sizeof(rect));
                    for(int y=top;y<top+height;y++)
                        assert(fwrite(film_screen+((size_t)y*RG34XX_FB_WIDTH+left)*4,4,style.width,raster)==(size_t)style.width);
                }
                struct screen_text_result r=screen_text_result();
                runs+=r.runs;frames++;
                if(r.box||r.screen||r.overlaps||r.missing||r.cuts){
                    printf("FIND %u %d %u %u %u %u %u %u\n",l,mode,quick_at,
                           r.box,r.screen,r.overlaps,r.missing,r.cuts);
                    findings++;
                }
            }
        }
    }
    sys_close(menu_dim_light_fd);
    printf("quick frames=%u runs=%u findings=%u\n",frames,runs,findings);
    if(raster)assert(!fclose(raster));
    return 0;
}
