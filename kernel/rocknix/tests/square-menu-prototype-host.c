/* K1 host-only plain-menu content and footer. No background art or startup. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
int main(int argc,char **argv) {
    assert(argc==3);
    film_root=argv[1];fb=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=catalog_load_result=1;
    battery_percent=64;
    const u32 pages[]={MENU_NODE_MANAGE,MENU_NODE_MANAGE_SCREEN,MENU_NODE_MANAGE_GAMES,MENU_NODE_MANAGE_BATTERY};
    FILE *out=fopen(argv[2],"wb");assert(out);
    unsigned maximum=0;
    collections_read=1; favorites_loaded=1; recent_loaded=1; pictures_mode=PICTURES_OFF;
    for(unsigned p=0;p<=sizeof(pages)/sizeof(*pages);p++){
        if(p<sizeof(pages)/sizeof(*pages)){
            (void)go_to_menu_page(pages[p],pages[p]);
            assert(view==VIEW_MENU&&menu_page==pages[p]&&menu_row_count);
        }else{
            view=VIEW_COLLECTIONS;collection_count=24;
            for(unsigned i=0;i<collection_count;i++){
                snprintf(collection_file[i],sizeof(collection_file[i]),"Original %02u",i+1);
                snprintf(collection_label[i],sizeof(collection_label[i]),"ORIGINAL %02u",i+1);
            }
            assert(current_count()==24);
        }
        selection=0;
        struct launcher_palette pal;load_launcher_palette(&pal);
        rectangle(0,0,RG34XX_FB_WIDTH,RG34XX_FB_HEIGHT,pal.background);
        draw_content_rows(&pal,0,MENU_PAGE_ROWS);
        draw_help(&pal);
        assert(fwrite(film_screen,1,sizeof(film_screen),out)==sizeof(film_screen));
        if(current_count()>maximum)maximum=current_count();
        printf("page=%u count=%u rows=%u footer=%d\n",p,current_count(),MENU_PAGE_ROWS,MENU_HELP_Y);
    }
    printf("largest list=%u\n",maximum);
    assert(!fclose(out));
}
