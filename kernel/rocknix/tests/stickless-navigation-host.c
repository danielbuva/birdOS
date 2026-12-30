/* H2: compare the real shared list navigation under ordinary input.
 * No evdev, card, app process or device. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "bird-kit.h"

static struct kit_event quit_event(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){ KIT_QUIT, 0 };
}
static const char *label(void *data, int row)
{
    (void)data; (void)row;
    return "Original entry";
}
static uint32_t expected[KIT_W * KIT_H];

int main(void)
{
    static const int sizes[] = { 1, 7, 25 };
    static const int pad[] = { KIT_UP, KIT_DOWN, KIT_LEFT, KIT_RIGHT };
    static const int stick[] = { KIT_STICK_UP, KIT_STICK_DOWN, KIT_STICK_LEFT, KIT_STICK_RIGHT };
    static const int types[] = { KIT_PRESS, KIT_REPEAT };
    unsigned comparisons = 0;

    kit_open_inside(quit_event, NULL);
    for (unsigned n = 0; n < sizeof sizes / sizeof *sizes; n++)
    for (int selected = 0; selected < sizes[n]; selected++)
    for (unsigned d = 0; d < sizeof pad / sizeof *pad; d++)
    for (unsigned t = 0; t < sizeof types / sizeof *types; t++) {
        struct kit_list a = { .count = sizes[n], .selected = selected,
                              .rows = 5, .scale = 3, .label = label };
        struct kit_list b = a;
        kit_page("ORIGINAL LIST");
        kit_list_draw(&a);
        assert(kit_list_event(&a, (struct kit_event){types[t], pad[d]}));
        memcpy(expected, kit_canvas(), sizeof expected);
        kit_page("ORIGINAL LIST");
        kit_list_draw(&b);
        assert(kit_list_event(&b, (struct kit_event){types[t], stick[d]}));
        assert(a.selected == b.selected && a.top == b.top);
        assert(a.selected >= 0 && a.selected < a.count);
        assert(!memcmp(expected, kit_canvas(), sizeof expected));
        comparisons++;
    }
    printf("PASS %u identical D-pad/stick navigation states and pixel canvases\n", comparisons);
    return 0;
}
