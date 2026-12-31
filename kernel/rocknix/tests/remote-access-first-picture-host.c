/* V3: actual disabled Remote Access screen, presentation only. */
#define main remote_program_main
#include "../../../apps/remote-access/remote.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==2 && !show.on);
    first_picture_begin(argv[1]);
    kit_open_inside(idle,NULL);draw();
    measure_end();assert(!show.on);
    first_picture_capture();return 0;
}
