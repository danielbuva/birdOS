/* Rows supplied by DSperate and the ports kiosk, actual common renderer.
 * Original in-memory values; no game, input socket, state or device. */
#define main game_menu_program_main
#include "../../../apps/game-menu/game-menu.c"
#undef main
static struct kit_event wait_one(int limit,void *data){
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static FILE *out;
static void capture(void){
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
static void picture(void){
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    kit_look.width=720;kit_look.x=1;
    measure();
    for(int i=0;i<count;i++)draw_row(i);
    draw_note();capture();
    if(KIT_W<720){
        if(box.x<0||box.x+box.w>KIT_W)exit(4);
        unsigned actual=0,expected=0;
        for(int i=(note_y-2)*KIT_W;i<(note_y+NOTE)*KIT_W;i++)actual+=kit_canvas()[i]==KIT_QUIET;
        kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
        kit_text_wrap(12,80,KIT_W-24,2,KIT_QUIET,rows[selected].note);
        for(int i=76*KIT_W;i<200*KIT_W;i++)expected+=kit_canvas()[i]==KIT_QUIET;
        if(actual!=expected){fprintf(stderr,"note %d %u != %u\n",selected,actual,expected);exit(5);}
    }
}
int main(int argc,char **argv){
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    add("save","SAVE STATE","1","k<","THIS SLOT IS EMPTY");
    add("load","LOAD STATE","1","k<x","NOTHING SAVED HERE");
    add("fast","FAST FORWARD","ON","k","GAME SHORTCUT: MENU + R2");
    add("reset","RESTART GAME","","!","UNSAVED PROGRESS WILL BE LOST");
    add("settings","ALL SETTINGS","","","PICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS");
    for(int i=0;i<count;i++){selected=i;picture();}
    count=0;selected=0;
    add("fast","FAST FORWARD","OFF","k","GAME SHORTCUT: MENU + R2");
    picture();
    count=0;selected=0;
    add("zoom","ZOOM","OFF","<",MENU_ZOOM_NOTE);
#ifdef BIRD_DEVICE_NO_STICKS
    if(strcmp(rows[0].note,"@ZOOM LEFT OR RIGHT|PAN M + dpad"))return 6;
#else
    if(strcmp(rows[0].note,MENU_ZOOM_NOTE))return 6;
#endif
    measure();
    draw_note();
    return fclose(out)!=0;
}
