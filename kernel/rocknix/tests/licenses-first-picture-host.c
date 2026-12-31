/* V3: ordinary Licenses first list from original in-memory entries.
 * No actual notices, About hardware reads, or settings operations. */
#define main licenses_program_main
#include "../../../tools/system/bird-licenses.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"

static struct kit_event idle(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}
#ifndef LICENSES_ACQUIRE
int main(int argc, char **argv)
{
    assert(argc == 2);
    static char *original[] = {"00 Original System.txt", "Alpha.txt",
        "Bird Fixture.txt", "Canvas.txt", "Draw.txt", "Example.txt",
        "Frame.txt", "Guide.txt", "Illustration.txt", "List.txt",
        "Menu.txt", "Notice.txt"};
    names = original;
    count = sizeof(original) / sizeof(original[0]);
    first_picture_begin(argv[1]);
    kit_open_inside(idle, NULL);
    assert(!licenses("."));
    measure_end();
    assert(names == original && count == 12 && !strcmp(label(NULL, 0), "Original System"));
    first_picture_capture();
    return 0;
}
#else
/* Scan the same original names, without opening any notice body. */
int main(int argc, char **argv)
{
    assert(argc == 3 && !names && !count);
    static const char *const original[] = {"00 Original System.txt", "Alpha.txt",
        "Bird Fixture.txt", "Canvas.txt", "Draw.txt", "Example.txt",
        "Frame.txt", "Guide.txt", "Illustration.txt", "List.txt",
        "Menu.txt", "Notice.txt"};
    first_picture_begin(argv[2]);
    kit_open_inside(idle, NULL);
    assert(!licenses(argv[1]));
    measure_end();
    assert(count == 12 && !strcmp(label(NULL, 0), "Original System"));
    for (int i=0;i<count;i++) assert(!strcmp(names[i],original[i]));
    for (int i=0;i<count;i++) free(names[i]);
    free(names);
    first_picture_capture();
    return 0;
}
#endif
