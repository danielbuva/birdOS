/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Real menu reads/writes on a provided original test card, never a real one. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main

static void shot(const char *folder,const char *name,u32 lang) {
    char path[512];
    snprintf(path,sizeof(path),"%s/%s-%u.raw",folder,name,lang);
    FILE *f=fopen(path,"wb");
    if(!f||fwrite(film_screen,1,sizeof(film_screen),f)!=sizeof(film_screen)||fclose(f))exit(2);
}
static void controls_page(void) {
    view=VIEW_MENU;menu_page=MENU_NODE_MANAGE_CONTROLS;selection=0;
    menu_row_count=menu_page_rows(menu_page,menu_row,&menu_row_muted);
    read_page_settings();draw_screen();
}
#ifdef SETTING_BUTTON_TYPE
static void expect_axes(unsigned type,unsigned appearance,unsigned color) {
    use_layout();
    struct bird_controls c=layout_axes(button_layout);
    if(c.type!=type||c.appearance!=appearance||c.color!=color) exit(3);
    if(read_setting(SETTING_BUTTON_TYPE)!=type||
       read_setting(SETTING_BUTTON_HINT_STYLE)!=appearance||
       read_setting(SETTING_BUTTON_HINT_COLOR)!=color)exit(4);
}
static int fits(void) {
    for(u32 row=0;row<menu_row_count;row++){
        u32 node=menu_row[row];
        if(menu_node[node].kind!=MENU_KIND_SETTING)continue;
        u32 setting=menu_node[node].target;
        u32 old=setting_value[setting];
        for(u32 i=0;i<menu_setting[setting].count;i++){
            struct row_value value;
            set_setting_value(node,i);
            if(!row_value_of(item_name(ITEM_NODE|node),&value)||value.room!=value.length)return 0;
        }
        set_setting_value(node,old);
    }
    return 1;
}
#endif
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    film_root=argv[1];fb=film_screen;framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=1;use_layout();use_language(0);controls_page();shot(argv[2],"legacy",0);
#ifndef SETTING_BUTTON_TYPE
    return 1; /* the old screen has only the coupled choices */
#else
    if(button_layout!=layout_named("gamecube",8,"colour",6))return 3;
    expect_axes(TYPE_LEGACY_CUBE,APPEAR_GAMECUBE,COLOR_COLOUR);
    if(next_setting_value(SETTING_BUTTON_TYPE,TYPE_LEGACY_CUBE,1)!=TYPE_NORMAL||
       next_setting_value(SETTING_BUTTON_TYPE,TYPE_LEGACY_CUBE,-1)!=TYPE_SWAP_BOTH)return 4;
    if(write_setting(SETTING_BUTTON_HINT_STYLE,APPEAR_NES))return 5;
    expect_axes(TYPE_LEGACY_CUBE,APPEAR_NES,COLOR_COLOUR);
    controls_page();shot(argv[2],"style",0);
    if(write_setting(SETTING_BUTTON_HINT_COLOR,COLOR_PURPLE))return 5;
    expect_axes(TYPE_LEGACY_CUBE,APPEAR_NES,COLOR_PURPLE);
    controls_page();shot(argv[2],"color",0);
    if(write_setting(SETTING_BUTTON_TYPE,TYPE_SWAP_BOTH))return 5;
    expect_axes(TYPE_SWAP_BOTH,APPEAR_NES,COLOR_PURPLE);
    if(layout_code(button_layout,305)!=304||layout_code(button_layout,304)!=305||
       layout_code(button_layout,308)!=307||layout_code(button_layout,307)!=308)return 6;
    for(u32 lang=0;lang<menu_setting[SETTING_LANGUAGE].count;lang++){
        if(!use_language(lang))return 7;
        controls_page();
        if(!fits())return 8;
        shot(argv[2],"independent",lang);
    }
    puts("legacy custom preserved until explicit Type edit; all three axes independent; 10 language rows fit");
    return 0;
#endif
}
