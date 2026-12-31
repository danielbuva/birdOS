/* V3: actual script-kit ordinary list renderer, original in-memory rows.
 * No script, process, updater, file writes, or service. */
#define main ask_program_main
#include "../../../apps/kit/bird-ask.c"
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
    assert(argc == 2);
    static char *original[] = {"list", "ORIGINAL LIST", "A SELECT   B BACK", "2",
        "Alpha", "One", "Bravo", "Two", "Charlie", "Three", "Delta", "Four",
        "Echo", "Five", "Foxtrot", "Six", "Golf", "Seven", "Hotel", "Eight",
        "India", "Nine", "Juliet", "Ten", "Kilo", "Eleven", "Lima", "Twelve"};
    for (unsigned i = 0; i < sizeof(original) / sizeof(original[0]); i++)
        rows[i] = original[i];
    first_picture_begin(argv[1]);
    kit_open_inside(idle, NULL);
    int result = screen(sizeof(original) / sizeof(original[0]));
    measure_end();
    assert(result == 3 && paired && !strcmp(label(NULL, 2), "Charlie") &&
           !strcmp(value(NULL, 2), "Three"));
    first_picture_capture();
    return 0;
}
