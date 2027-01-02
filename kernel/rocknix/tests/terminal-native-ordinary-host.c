/* T3x: actual Terminal's libvterm cells and in-memory painting. No shell/PTY. */
#define main terminal_program_main
#ifndef TERMINAL_SOURCE
#define TERMINAL_SOURCE "../../../apps/terminal/terminal.c"
#endif
#include TERMINAL_SOURCE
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

#ifndef BIRD_FIRST_PICTURE
/* Q9p: compare the existing dirty-row route with a complete repaint reference.
 * No shell: literal terminal glyph/cursor updates are fed to real libvterm. */
__attribute__((noinline,used)) void measure_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline,used)) void measure_end(void) { __asm__ volatile("" ::: "memory"); }

static int redraw_case(const char *kind, const char *mode, const char *path)
{
    bool dense=strstr(kind,"-dense")!=NULL, scroll=strstr(kind,"-scroll")!=NULL;
    bool decorated=strstr(kind,"-decorated")!=NULL;
    if(dense) {
        char text[COLUMNS+1];
        for(int i=0;i<columns-1;i++)text[i]=(char)('A'+i%26);
        text[columns-1]=0;write_text(text);
    } else if(decorated)
        write_text("\033[4m    \033[0m\033[9m Strike \033[0m\033[42m   \033[0m");
    else if(scroll) {
        const char *line="Original row\r\n";
        for(int i=0;i<rows+4;i++)
            assert(vterm_input_write(term,line,strlen(line))==strlen(line));
        vterm_screen_flush_damage(screen);draw_rows();
        assert(past_count>0 && !back);
    } else
        write_text("Original text\r\nSecond row");
    const char *text = strstr(kind,"-char") || dense || decorated ? "!" :
                       strstr(kind,"-line") ? "\r\nNext row" : "\033[1A";
    assert(!strcmp(mode,"old") || !strcmp(mode,"new"));
    measure_begin();
    if(scroll)look(1);
    else {
        assert(vterm_input_write(term,text,strlen(text))==strlen(text));
        vterm_screen_flush_damage(screen);
        if (!strcmp(mode,"old")) all_dirty();
        draw_rows();
    }
    measure_end();
    if(scroll)assert(back==1 && past_count>0);
    FILE *out=fopen(path,"wb"); assert(out);
    assert(fwrite(kit_canvas(),sizeof(uint32_t),KIT_W*KIT_H,out)==KIT_W*KIT_H);
    assert(!fclose(out));
    assert(pty.fd==-1 && !shell);
    vterm_free(term); on_clear(NULL); kit_close();
    return 0;
}
#endif

int main(int argc, char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc == 2);
    small=false;
    first_picture_begin(argv[1]);
#else
    assert(argc == 2 || argc == 4);
    small = !strncmp(argv[1], "small", 5);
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
#ifndef BIRD_FIRST_PICTURE
    if(argc==4) return redraw_case(argv[1],argv[2],argv[3]);
#endif
    assert(cell_h==(small?16:24) && cell_w==(small?8:12) && pty.fd==-1);
    /* The pinned Spleen space is blank in both sizes. */
    for(int i=0;i<16;i++)assert(glyph_8x16[0][i]==0);
    for(int i=0;i<24;i++)assert(glyph_12x24[0][i]==0);
    /* Blank paper, cursor, underline and strike all keep the original
     * completed cell and leave neighboring pixels alone. */
    static uint32_t blank_pixels[24*KIT_W];
    for(int glyph=0;glyph<2;glyph++)for(int decor=0;decor<4;decor++)
        for(int turned=0;turned<2;turned++) {
            struct cell blank={.letter=glyph?' ':0,
                .ink=0x00c05a19U|(decor&1?UNDER:0)|(decor&2?STRIKE:0),
                .paper=0x005c7342U};
            for(int k=0;k<24*KIT_W;k++)blank_pixels[k]=0x00edacdcU;
            draw_cell(blank_pixels+1,blank,turned!=0);
            uint32_t ink=turned?KIT_ACTIVE_TEXT:blank.ink&0xffffff,
                     paper=turned?KIT_ACTIVE:blank.paper;
            for(int y=0;y<cell_h;y++) {
                bool mark=((decor&1)&&y==cell_h-2)||((decor&2)&&y==cell_h/2);
                assert(blank_pixels[y*KIT_W]==0x00edacdcU);
                for(int x=0;x<cell_w;x++)
                    assert(blank_pixels[y*KIT_W+x+1]==(mark?ink:paper));
                assert(blank_pixels[y*KIT_W+cell_w+1]==0x00edacdcU);
            }
        }
    /* Every available pinned font glyph: the original single-pixel mask
     * is an independent reference for the adjacent-pixel painter. */
    int glyphs=small?COUNT(code_8x16):COUNT(code_12x24);
    const uint16_t *codes=small?code_8x16:code_12x24;
    for(int glyph=0;glyph<glyphs;glyph++) {
        struct cell shown={.letter=codes[glyph],.ink=0x00c05a19U,.paper=0x005c7342U};
        draw_cell(blank_pixels+1,shown,false);
        for(int y=0;y<cell_h;y++) {
            unsigned bits=small?(unsigned)glyph_8x16[glyph][y]<<8:glyph_12x24[glyph][y];
            for(int x=0;x<cell_w;x++)
                assert(blank_pixels[y*KIT_W+x+1]==((bits&(0x8000U>>x))?shown.ink:shown.paper));
        }
    }
#ifdef BIRD_TERMINAL_INITIAL_REFERENCE
    /* The first picture must match the established cursor-row painter.
     * The same libvterm reset supplies the blank cells and cursor. */
    static uint32_t first[KIT_W*KIT_H];
    memcpy(first,kit_canvas(),sizeof(first));
    assert(cursor_shown && cursor.row>=0 && cursor.row<rows &&
           cursor.col>=0 && cursor.col<columns);
    dirty[cursor.row]=true;
    draw_rows();
    draw_help();
    if (typing) kit_keys_draw(&keys);
    assert(!memcmp(first,kit_canvas(),sizeof(first)));
#endif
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
