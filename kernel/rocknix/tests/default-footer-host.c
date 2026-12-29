/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The default menu's actual footer, on a fictitious empty library. */
#define FILM_PLAIN 1
#define BIRD_PROFILE_DEEP 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main

static int bad;
static void shot(const char *folder, const char *name, u32 language_number)
{
    char path[512];
    snprintf(path,sizeof(path),"%s/%s-%u.raw",folder,name,language_number);
    FILE *f=fopen(path,"wb");
    if (!f || fwrite(film_screen,1,sizeof(film_screen),f)!=sizeof(film_screen) || fclose(f))
        exit(2);
}
static void systems(void) {
    view=VIEW_SYSTEMS; selection=0; storage_ready=1; together=0; menu_lock=0;
}
static void play(void) {
    view=VIEW_MENU; menu_page=MENU_NODE_PLAY; menu_row_count=1;
    menu_row[0]=MENU_NODE_PLAY; selection=0; catalog_load_result=1;
}
static u32 px(int x,int y) { return ((u32 *)film_screen)[y*720+x]; }
static void note_bounds(const struct launcher_palette *p,int *top,int *bottom) {
    *top=480; *bottom=-1;
    for(int y=MENU_FOOTER_Y;y<MENU_HELP_TOP;y++)
        for(int x=MENU_FOOTER_X;x<MENU_FOOTER_X+MENU_TOP_BAR_WIDTH;x++)
            if(px(x,y)==p->muted){if(y<*top)*top=y;if(y>*bottom)*bottom=y;}
}
static void clear_all_notes(void) {
    restore_footer_background(MENU_FOOTER_Y,MENU_NOTE2_TOP+MENU_STATUS_INK_H-MENU_FOOTER_Y);
    note_above=0;
}
static void compare_redraw(const struct launcher_palette *p,int long_note) {
    static u8 drawn[RG34XX_FB_BYTES];
    if(long_note) play(); else systems();
    redraw_pending_status_region(p);
    memcpy(drawn,film_screen,sizeof(drawn));
    clear_all_notes();
    draw_pending_status(p);
    if(memcmp(drawn+MENU_FOOTER_Y*RG34XX_FB_STRIDE,film_screen+MENU_FOOTER_Y*RG34XX_FB_STRIDE,
              (MENU_HELP_TOP-MENU_FOOTER_Y)*RG34XX_FB_STRIDE)){
        fprintf(stderr,"incremental note differs from clean one\n");bad++;
    }
}
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    film_root=argv[1];fb=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    struct launcher_palette p;
    load_launcher_palette(&p);
    for(u32 tongue=0;tongue<menu_setting[SETTING_LANGUAGE].count;tongue++){
        if(!use_language(tongue))return 2;
        systems();footer_background_captured=0;note_above=0;
        draw_screen();
        int top,bottom;note_bounds(&p,&top,&bottom);
        printf("language %u note %d..%d\n",tongue,top,bottom);
        shot(argv[2],"systems",tongue);
        if(bottom<top || abs(top+bottom-847)>6)bad++;
        compare_redraw(&p,1);shot(argv[2],"long",tongue);
        compare_redraw(&p,0);
        pending_launch.kind=PENDING_LAUNCH_TOOL;
        pending_launch.index=MENU_NODE_MANAGE_SCREEN_BRIGHTNESS;
        compare_redraw(&p,0);
        pending_launch.kind=PENDING_LAUNCH_NONE;
        compare_redraw(&p,0);
    }
    if(!use_language(0))return 2;
    /* A complete settings page with a real short note, not an empty list. */
    view=VIEW_MENU;
    menu_page=menu_node[MENU_NODE_MANAGE_BATTERY_RESUME].parent;
    menu_row_count=menu_page_rows(menu_page,menu_row,&menu_row_muted);
    (void)read_page_settings();
    for(u32 row=0;row<menu_row_count;row++)
        if(menu_row[row]==MENU_NODE_MANAGE_BATTERY_RESUME)selection=row;
    (void)set_setting_value(MENU_NODE_MANAGE_BATTERY_RESUME,2);
    draw_screen();shot(argv[2],"settings",0);
    systems();
    for(u32 layout=0;layout<LAYOUT_COUNT;layout++){
        button_layout=layout;
        for(int i=0;i<4;i++){
            char button="ABXY"[i],name[2]={button,0};
            char mark=bird_key_letter(name);
            rectangle(0,0,14,14,p.background);
            u64 rect=bird_profile_deep.rectangle_calls;
            draw_face_button(0,0,button,&p);
            u64 calls=bird_profile_deep.rectangle_calls-rect;
            if(!mark){
                u32 hash=2166136261U;
                for(int y=0;y<14;y++)for(int x=0;x<14;x++)hash=(hash^px(x,y))*16777619U;
                printf("shape %u %c: %08x\n",layout,button,hash);
                continue;
            }
            u32 ink=bird_key_ink(name,p.ink);
            int left=14,right=-1,top=14,bottom=-1,n=0;
            for(int y=0;y<14;y++)for(int x=0;x<14;x++)if(px(x,y)==ink){
                n++;if(x<left)left=x;if(x>right)right=x;if(y<top)top=y;if(y>bottom)bottom=y;
            }
            printf("badge %u %c: ink %d, bounds %d,%d-%d,%d, rectangles %llu\n",
                   layout,mark,n,left,top,right,bottom,(unsigned long long)calls);
            int old_calls=mark=='A'||mark=='D'?17:mark=='B'?16:mark=='C'?14:mark=='X'?18:15;
            if(n<28||right-left!=7||bottom-top!=9||left<2||right>11||top<2||bottom>11||calls>(u64)old_calls)bad++;
        }
    }
    return bad!=0;
}
