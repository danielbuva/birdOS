/* V3: actual Profiles list drawing with original in-memory persons.
 * No profile files, selection, mounting, restoration, or user data. */
#define main profiles_program_main
#include "../../../tools/system/bird-players.c"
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
    people[0] = (struct person){.id="1", .name="Original Player", .kind=PLAYER};
    people[1] = (struct person){.id="2", .name="Original Child", .kind=KID};
    people[2] = (struct person){.id="3", .name="Original Guest", .kind=REMOVED};
    people_count = 3;
    strcpy(now, "1");
    first_picture_begin(argv[1]);
    kit_open_inside(idle, NULL);
    struct kit_list list = profile_list();
    profile_picture(&list);
    measure_end();
    assert(list.count == 5 && list.selected == 0 && row_count == 3 &&
           people_count == 3 && !strcmp(value(NULL, 0), "PLAYING"));
    first_picture_capture();
    return 0;
}
