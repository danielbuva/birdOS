/* V3: actual original flat welcome greeting, no voice or actions. */
#define main welcome_program_main
#include "../../../apps/welcome/welcome.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==2);
    flat=true;shown=INT_MAX;fade=16;parts="wifi,sharing,scraper,books,store";
    struct state st={HELLO,0};
    first_picture_begin(argv[1]);
    kit_open_inside(idle,NULL);draw(&st,false);
    measure_end();assert(st.turn==HELLO && speech[0]);
    first_picture_capture();return 0;
}
