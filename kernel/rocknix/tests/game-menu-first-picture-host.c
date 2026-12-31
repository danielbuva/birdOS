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
    return 0;
}
