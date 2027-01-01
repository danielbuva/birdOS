/* Actual game menu and switcher display only. The only reads are fictional
 * battery numbers supplied by the fixture; no game, audio, input or socket. */
#define main game_menu_program_main
#include "../../../apps/game-menu/game-menu.c"
#undef main
#include "screen-text-audit.h"
#include <assert.h>
static FILE *raster;
static void capture_box(struct box b){
    if(!raster)return;
    int rect[]={b.x,b.y,b.w,b.h};
    assert(fwrite(rect,1,sizeof(rect),raster)==sizeof(rect));
    for(int y=b.y;y<b.y+b.h;y++)assert(fwrite(kit_canvas()+y*KIT_W+b.x,4,b.w,raster)==(size_t)b.w);
}
static unsigned frames,runs,cuts,issues;
static struct kit_event none(int limit,void *data){
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static void check(const char *part,int state){
    struct screen_text_result r=screen_text_result();
    frames++;runs+=r.runs;cuts+=r.allowed_cuts;
    if(r.box||r.screen||r.overlaps||r.missing||r.cuts){
        printf("FIND %s %d %u %u %u %u %u\n",part,state,r.box,r.screen,r.overlaps,r.missing,r.cuts);
        issues++;
    }
}
static void menu_frame(int width,int state){
    kit_look.width=width;
    measure();
    screen_text_frame("game menu");
    screen_text_box(box.x,box.y,box.w,box.h);
    screen_text_allow_cut(true); /* original title may be shortened, check all selected rows separately */
    draw();capture_box(box);
    check("menu",state);
    screen_text_frame("game menu selected row");
    int y=list_y+(selected-top)*ROW;
    screen_text_box(left,y,right-left,ROW);
    screen_text_allow_cut(false);
    draw_row(selected);
    check("row",state);
    screen_text_frame("game menu note");
    screen_text_box(left,note_y-4,right-left,NOTE+4);
    draw_note();
    check("note",state);
}
int main(int argc,char **argv){
    if(argc>2)return 2;
    if(argc==2){raster=fopen(argv[1],"wb");assert(raster); }
    kit_open_inside(none,NULL);
    const char *const prompts[] = {
        "GAME SHORTCUT: MENU + R2",
        "GAME SHORTCUT: MENU + X",
        "PRESS MENU + Y TO OPEN IT IN GAME",
        "MENU + A MOVES IT. A HERE CLOSES IT"
    };
    const char *const sp_prompts[] = {
        "GAME SHORTCUT: M + R2",
        "GAME SHORTCUT: M + X",
        "PRESS M + Y TO OPEN IT IN GAME",
        "M + A MOVES IT. A HERE CLOSES IT"
    };
    for (unsigned i=0;i<sizeof prompts/sizeof *prompts;i++) {
        add("control","CONTROL","","k",prompts[i]);
        assert(!strcmp(rows[0].note,EXPECT_MENU_M ? sp_prompts[i]:prompts[i]));
        count=0;
    }
    snprintf(name,sizeof(name),"%s","ORIGINAL FICTIONAL ADVENTURE WITH A VERY LONG DISPLAY TITLE");
    kit_look.x=kit_look.y=1;kit_look.border=4;kit_look.rows=7;
    add("resume","RESUME GAME","","k","");
    add("save","SAVE STATE","10","k<","THIS SLOT IS EMPTY");
    add("load","LOAD STATE","10","k<x","NOTHING SAVED HERE");
    add("fast","FAST FORWARD","OFF","k","GAME SHORTCUT: MENU + R2");
    add("picture","GAME PICTURE","","","PICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS");
    add("restart","RESTART GAME","","!","UNSAVED PROGRESS WILL BE LOST");
    add("settings","ALL SETTINGS","","","");
    add("power","PERFORMANCE MODE","BALANCED","k<","");
    for(int w=0;w<2;w++){
        top=0;
        for(selected=0;selected<count;selected++)menu_frame(w?440:720,w*count+selected);
    }

    /* No artwork lookup: all cards are pre-marked as looked, with entirely
     * original flat pictures for their neighbours. */
    static uint32_t tile[4]={0x182030,0x303840,0x405060,0x607080};
    others[0]=(struct other){.kind=CARD_MUSIC,.name="Original track",.looked=true,.picture=tile,.w=2,.h=2};
    others[1]=(struct other){.kind=CARD_NOW,.name="Original game",.path="/storage/roms/GB/Original.gb",.looked=true,.picture=tile,.w=2,.h=2};
    others[2]=(struct other){.kind=CARD_PAST,.name="Original fictional long title for a game card",.path="/storage/roms/GBA/Original.gba",.looked=true,.picture=tile,.w=2,.h=2};
    other_count=3;
    for(int paused=0;paused<2;paused++){
        music.paused=paused;
        for(other_at=0;other_at<other_count;other_at++){
            struct box b=switcher_box();
            uint32_t *picture=others[other_at].picture;
            others[other_at].picture=NULL;
            screen_text_frame("switcher");
            screen_text_box(b.x,b.y,b.w,b.h);
            screen_text_allow_cut(true); /* selected game's long title */
            draw_switcher((float)other_at,1,1);capture_box(b);
            check("switcher",paused*3+other_at);
            others[other_at].picture=picture;
        }
    }
    printf("frames=%u runs=%u allowed_cuts=%u findings=%u\n",frames,runs,cuts,issues);
    if(raster)assert(!fclose(raster));
    return 0;
}
