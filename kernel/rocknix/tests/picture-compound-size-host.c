/* Actual system list with original valid in-memory compound choices. */
#define main picture_program_main
#include "../../../apps/picture/picture.c"
#undef main
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static unsigned ink(const uint32_t *pixels,int y,int end,uint32_t color) {
    unsigned n=0;
    for(int i=y*KIT_W;i<end*KIT_W;i++)n+=pixels[i]==color;
    return n;
}
static void check_rows(void) {
    if(!KIT_NARROW && !KIT_TALL)return;
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof(saved));
    for(int r=1;r<=2;r++){
        char value[64];snprintf(value,sizeof(value),"%s",list_value(NULL,r));
        if(!*value||kit_text_width(value,2)>KIT_W-124)exit(5);
        if(KIT_TALL && kit_text_width(list_label(NULL,r),3)+kit_text_width(value,3)+18<=KIT_W-124)continue;
        int y=80+r*44;
        uint32_t name_color=r==list.selected?KIT_ACTIVE_TEXT:KIT_TEXT;
        uint32_t value_color=r==list.selected?KIT_ACTIVE_TEXT:KIT_QUIET;
        uint32_t back=r==list.selected?KIT_ACTIVE:KIT_BACK;
        kit_fill(0,0,KIT_W,KIT_H,back);
        kit_text(62,82,2,name_color,list_label(NULL,r));
        kit_text_right(KIT_W-62,98,2,value_color,value);
        for(int row=80;row<120;row++){
            if(memcmp(saved+(y+row-80)*KIT_W+50,kit_canvas()+row*KIT_W+50,(KIT_W-100)*4U)){
                fprintf(stderr,"compound row %d differs\n",r);exit(6);
            }
        }
    }
    memcpy(kit_canvas(),saved,sizeof(saved));
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    FILE *out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    for(int i=0;i<ALL;i++){
        if(!strcmp(all[i].folder,"ARDUBOY"))shown[0]=i;
        if(!strcmp(all[i].folder,"SUPERVISION"))shown[1]=i;
    }
    systems=2;
    now.data="arduboy.ratio=full\narduboy.integerscale=1\narduboy.smooth=1\nsupervision.ratio=squarepixel\nsupervision.integerscale=1\nsupervision.smooth=1\n";
    usual.data="";
    look.data="glow scanlines ARDUBOY\noff off SUPERVISION\n";
    list=(struct kit_list){.count=3,.label=list_label,.value=list_value,.selected=1};
#if KIT_NARROW || KIT_TALL
    list.stack_long_value=true;
#endif
    at=SYSTEMS;screen_text_frame("picture systems");draw("");screen_text_report("picture",0);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check_rows();
    screen_text_frame("picture partial");
    if(!kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN})||list.selected!=2)return 4;
    screen_text_report("picture",1);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check_rows();
    screen_text_frame("picture redraw");draw("");screen_text_report("picture",2);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
    check_rows();
    int audit_state=3;
    at=PAGE;
    for(open_row=0;open_row<=systems;open_row++){
        page=picture_options();
        for(page.selected=0;page.selected<page.count;page.selected++){
            screen_text_frame("picture options");draw("");
            screen_text_report("picture",audit_state++);
            if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        }
    }
    open_row=1;
    static char *original_games[]={"Original game","Original fictional long game name with several words for the per-game picture options"};
    games=original_games;game_count=2;
    games_list=(struct kit_list){.count=game_count,.label=game_label,.value=game_value};
    for(games_list.selected=0;games_list.selected<game_count;games_list.selected++){
        at=GAMES;screen_text_frame("picture game list");draw("");
        screen_text_report("picture",audit_state++);
            if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        at=GAME;
        game_page=picture_game_options();
        for(game_page.selected=0;game_page.selected<game_page.count;game_page.selected++){
            screen_text_frame("picture one game");draw("");
            screen_text_report("picture",audit_state++);
            if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)return 3;
        }
    }
    return fclose(out)!=0;
}
