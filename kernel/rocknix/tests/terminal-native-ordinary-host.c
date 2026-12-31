/* T3x: actual Terminal's libvterm cells and in-memory painting. No shell/PTY. */
#define main terminal_program_main
#include "../../../apps/terminal/terminal.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"

static struct kit_event idle(int limit, void *data)
{ (void)limit; (void)data; return (struct kit_event){KIT_QUIT, 0}; }

static void write_text(const char *s)
{
    assert(vterm_input_write(term, s, strlen(s)) == strlen(s));
    vterm_screen_flush_damage(screen);
    draw_rows();
}

int main(int argc, char **argv)
{
    assert(argc == 2);
#ifdef BIRD_FIRST_PICTURE
    small=false;
    first_picture_begin(argv[1]);
#else
    small = !strcmp(argv[1], "small");
#endif
    columns = KIT_W / (small ? 8 : 12);
    rows = terminal_rows(true, HELP_H, small);
    static const VTermScreenCallbacks callbacks = {
        .damage=on_damage, .movecursor=on_cursor, .settermprop=on_property,
        .sb_pushline=on_push, .sb_popline=on_pop, .sb_clear=on_clear
    };
    term=vterm_new(rows,columns); assert(term);
    kit_open_inside(idle,NULL);
    vterm_set_utf8(term,1);
    screen=vterm_obtain_screen(term);
    vterm_screen_set_callbacks(screen,&callbacks,NULL);
    vterm_screen_enable_altscreen(screen,1);
    vterm_screen_set_damage_merge(screen,VTERM_DAMAGE_ROW);
    VTermColor ink,paper;
    vterm_color_rgb(&ink,KIT_TEXT>>16&255,KIT_TEXT>>8&255,KIT_TEXT&255);
    vterm_color_rgb(&paper,KIT_BACK>>16&255,KIT_BACK>>8&255,KIT_BACK&255);
    vterm_screen_set_default_colors(screen,&ink,&paper);
    vterm_screen_reset(screen,1);
    arrange();
#ifdef BIRD_FIRST_PICTURE
    measure_end();
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    printf("direct_pixels=%llu\n",(unsigned long long)terminal_first_picture_pixels);
#endif
    vterm_free(term); on_clear(NULL); kit_close();
    return 0;
#endif
    assert(cell_h==(small?16:24) && cell_w==(small?8:12) && pty.fd==-1);
    write_text("Original\r\n\033[4mTest\033[0m");
    assert(cell_at((VTermPos){0,0}).letter=='O');
    struct cell c=cell_at((VTermPos){1,0});
    assert(c.letter=='T' && (c.ink&UNDER));
    const uint32_t *canvas=kit_canvas();
    for(int x=0;x<cell_w;x++)
        assert(canvas[(2*cell_h-2)*KIT_W+x]==(c.ink&0xffffff));
    for(int i=0;i<rows+4;i++) write_text("\r\nLine");
    assert(past_count>0 && past_count<=PAST);
    int n=past_count; look(1); assert(back==1 && past_count==n);
    look(-1); assert(back==0 && past_count==n);
    assert(pty.fd==-1 && !shell);
    vterm_free(term); on_clear(NULL); kit_close();
    assert(!past_count && !back);
    printf("PASS terminal %dx%d %s: real cells, underline, scrollback, no shell\n",KIT_W,KIT_H,small?"small":"large");
    return 0;
}
