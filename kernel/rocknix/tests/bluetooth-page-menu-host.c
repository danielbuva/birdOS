/* Consume only the original test page via the ordinary native menu's film
 * fixture. The transport is never started; film maps paths to the test tree. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

static u8 saved[RG34XX_FB_BYTES];
int main(int argc,char **argv)
{
    assert(argc==6);
    film_root=argv[1];
    fb=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=catalog_load_result=1;
    assert(read_menu_language(strcmp(argv[2],"-")?argv[2]:NULL));
    page_line(MENU_NODE_MANAGE_NETWORK_BLUETOOTH,"LOADING",NULL);
    page_state=PAGE_ASKED;
    draw_interactive_screen();
    page_take();
    assert(page_state==PAGE_SHOWN && view==VIEW_MENU);
    assert(menu_row_count==(unsigned)atoi(argv[3]));
    assert(!strcmp(served[0].id,"s") && selection==0);
    unsigned actionable=0, fit=0, scrolling=0;
    struct launcher_palette pal;
    load_launcher_palette(&pal);
    for(unsigned row=0;row<menu_row_count;row++){
        if(served[row].flags&SERVED_HEADING)continue;
        assert(served[row].a && *served[row].a);
        u32 node=SERVED_FIRST+row;
        const char *value=served_value(node);
        assert((int)string_length(value)*6*MENU_VALUE_SCALE < MENU_TEXT_WINDOW_WIDTH);
        int complete=string_length(served[row].label)<=served_letters(node);
        if(complete)fit++;
        selection=row;
        reset_selected_text_scroll();
        draw_interactive_screen();
        int top=MENU_CONTENT_Y+(int)row*MENU_ROW_SPACING;
        assert(top>=0 && top+MENU_ROW_H<=RG34XX_FB_HEIGHT);
        unsigned ink=0;
        for(int y=top;y<top+MENU_ROW_H;y++)
            for(int x=MENU_ROW_LEFT;x<MENU_ROW_LEFT+MENU_ROW_WIDTH;x++)
                ink+=((u32 *)film_screen)[y*(RG34XX_FB_STRIDE/4)+x]==pal.ink;
        assert(ink);
        if(!complete){
            assert(!strcmp(served[row].id,"02:00:00:00:00:01"));
            assert(selected_text_scroll.text==served[row].label && selected_text_scroll.deadline_ms);
            scrolling++;
        }
        memcpy(saved,film_screen,sizeof saved);
        draw_interactive_screen();
        assert(!memcmp(saved,film_screen,sizeof saved));
        actionable++;
    }
    assert(actionable==(unsigned)atoi(argv[4]));
    assert(scrolling==(unsigned)atoi(argv[5]) && fit+scrolling==actionable);
    printf("%u rows, %u complete actionable labels, %u bound scroll labels, full redraw repeat exact\n",menu_row_count,fit,scrolling);
    return 0;
}
