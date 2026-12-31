/* V3: actual game-menu overlay draw with original display-only rows
 * and two fictional gauge values. No game, controller, actual saves or device. */
#define main game_menu_program_main
#include "../../../apps/game-menu/game-menu.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"

static struct kit_event idle(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}

int main(int argc, char **argv)
{
    assert(argc == 4);
    assert(!setenv("MENU_BATTERY", argv[1], 1));
    assert(!setenv("MENU_LEFT", argv[2], 1));
    snprintf(name, sizeof(name), "%s", "ORIGINAL FICTIONAL TITLE");
    add("resume", "RESUME GAME", "", "k", "");
    add("save", "SAVE STATE", "1", "k<", "THIS SLOT IS EMPTY");
    add("load", "LOAD STATE", "1", "k<x", "NOTHING SAVED HERE");
    add("fast", "FAST FORWARD", "OFF", "k", "GAME SHORTCUT: MENU + R2");
    add("settings", "ALL SETTINGS", "", "", "");
    selected = 3;
    first_picture_begin(argv[3]);
    kit_open_inside(idle, NULL);
    kit_look.x = kit_look.y = 1;
    kit_look.width = 720;
    kit_look.border = 4;
    kit_look.rows = 7;
    draw();
    measure_end();
    assert(box.x >= 0 && box.y >= 0 && box.x + box.w <= KIT_W &&
           box.y + box.h <= KIT_H && selected == 3 && count == 5);
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    /* Ordinary overlay geometry on a known original background, outside
     * the saved and measured first picture. No look file is read. */
    const int widths[]={380,720}, edges[]={0,4,12};
    for(unsigned w=0;w<2;w++)for(unsigned e=0;e<3;e++)
        for(int pos=0;pos<=2;pos++) {
            kit_look.width=widths[w];kit_look.border=edges[e];
            kit_look.x=kit_look.y=pos;
            int edge=edges[e],x,y,wide,high;
            kit_fill(0,0,KIT_W,KIT_H,0x254366);
            (void)kit_damage(&x,&y,&wide,&high);
            draw();
            assert(kit_damage(&x,&y,&wide,&high)&&x==box.x&&y==box.y&&wide==box.w&&high==box.h);
            const uint32_t *pixels=kit_canvas();
            for(int yy=0;yy<KIT_H;yy++)for(int xx=0;xx<KIT_W;xx++) {
                int dx=xx-box.x,dy=yy-box.y;
                if(dx<0||dy<0||dx>=box.w||dy>=box.h)
                    assert(pixels[yy*KIT_W+xx]==0x254366);
                else if(dx<edge||dy<edge||dx>=box.w-edge||dy>=box.h-edge)
                    assert(pixels[yy*KIT_W+xx]==kit_look.edge);
            }
        }
#endif
    return 0;
}
