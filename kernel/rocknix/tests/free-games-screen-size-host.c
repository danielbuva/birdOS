/* Generated metadata only: actual shelf display without present/fetch/install. */
#define main free_games_program_main
#include "../../../apps/games/games.c"
#undef main
#include "screen-text-audit.h"
#include <assert.h>
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(int top,int end,uint32_t color) {
    unsigned n=0;
    for(int i=top*KIT_W;i<end*KIT_W;i++)n+=kit_canvas()[i]==color;
    return n;
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    struct shelf shelf=shelves[0];
#ifdef SQUARE_GAMES_LARGE
    assert(shelf.count==24);
    struct kit_list list={.count=shelf.count,.label=game_label,.value=game_value,.data=&shelf};
    bool guidance=false;here[0]=true;
    for(int i=0;i<3;i++){
        list.selected=i;
        struct game g=game_at(&shelf,i);
        screen_text_frame("original shelf");
        shelf_picture(&shelf,&list,&g,NULL,true,true,&guidance);
        screen_text_report("games",i);
        assert(list.rows==(KIT_TALL?12:7));
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    }
    return fclose(out)!=0;
#else
    struct kit_list list={.count=shelf.count,.label=game_label,.value=game_value,.data=&shelf,.selected=6};
    here[0]=true;bool guidance=false;
    const char *notes[]={NULL,wifi_off,NULL};
    for(int i=0;i<3;i++){
        const char *note=notes[i];
        bool redraw=i==0,status=true;
        struct game g=game_at(&shelf,list.selected);
        shelf_picture(&shelf,&list,&g,note,redraw,status,&guidance);
        if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        if(KIT_W<720){
            if(list.selected!=6||list.rows!=(i==1?6:7)||list.selected<list.top||list.selected>=list.top+list.rows)return 4;
            if(i==1){
                unsigned actual=ink(360,425,KIT_QUIET);
                static uint32_t saved[KIT_W*KIT_H];
                memcpy(saved,kit_canvas(),sizeof(saved));
                kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
                kit_text(12,366,2,KIT_QUIET,wifi_off);
                kit_text(12,388,2,KIT_QUIET,"Set up Wi-Fi in Settings > Network > Wi-Fi");
                if(actual!=ink(360,425,KIT_QUIET))return 5;
                memcpy(kit_canvas(),saved,sizeof(saved));
            }
        }
    }
    return fclose(out)!=0;
#endif
}
