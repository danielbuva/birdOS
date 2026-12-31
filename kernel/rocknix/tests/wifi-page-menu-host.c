/* E11b: actual native menu's consumer of the original in-memory display page. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>
static u8 saved[RG34XX_FB_BYTES];
int main(int argc,char **argv)
{
    assert(argc==5);
    film_root=argv[1];fb=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=catalog_load_result=1;
    assert(read_menu_language(strcmp(argv[2],"-")?argv[2]:NULL));
    page_line(MENU_NODE_MANAGE_NETWORK_WIFI,"LOADING",NULL);
    page_state=PAGE_ASKED;
    draw_interactive_screen();
    page_take();
    assert(page_state==PAGE_SHOWN && view==VIEW_MENU);
    assert(menu_row_count==(unsigned)atoi(argv[3]));
    assert(!strcmp(served[0].id,"s"));
    unsigned actionable=0;
    struct launcher_palette pal;
    load_launcher_palette(&pal);
    for(unsigned row=0;row<menu_row_count;row++){
        if(served[row].flags&SERVED_HEADING)continue;
        assert(served[row].a && *served[row].a);
        u32 node=SERVED_FIRST+row;
        const char *value=served_value(node);
        assert((int)string_length(value)*6*MENU_VALUE_SCALE<MENU_TEXT_WINDOW_WIDTH);
        selection=row;reset_selected_text_scroll();
        draw_interactive_screen();
        int top=MENU_CONTENT_Y+(int)row*MENU_ROW_SPACING;
        assert(top>=0 && top+MENU_ROW_H<=RG34XX_FB_HEIGHT);
        /* A known network that has not been heard is dimmed until
         * a fresh result arrives. Still readable and actionable. */
        int dim = !strcmp(argv[4], "saved") && row == 2;
        assert(!!(served[row].flags & SERVED_MUTED) == dim);
        u32 expected = dim ? pal.inert : pal.ink;
        unsigned ink=0;
        for(int y=top;y<top+MENU_ROW_H;y++)
            for(int x=MENU_ROW_LEFT;x<MENU_ROW_LEFT+MENU_ROW_WIDTH;x++)
                ink+=((u32 *)film_screen)[y*(RG34XX_FB_STRIDE/4)+x]==expected;
        assert(ink);
        if(string_length(served[row].label)>served_letters(node))
            assert(selected_text_scroll.text==served[row].label && selected_text_scroll.deadline_ms);
        memcpy(saved,film_screen,sizeof saved);
        draw_interactive_screen();
        assert(!memcmp(saved,film_screen,sizeof saved));
        actionable++;
    }
    assert(actionable==4);
    printf("%u rows, %u actionable, native repeat exact\n",menu_row_count,actionable);
    return 0;
}
