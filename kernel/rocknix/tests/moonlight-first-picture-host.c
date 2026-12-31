/* V3: actual isolated offline presentation, no pairing or stream. */
#define main moonlight_program_main
#include "../../../apps/moonlight/app.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==2);net=NET_OFF;
    first_picture_begin(argv[1]);
    kit_open_inside(idle,NULL);
    kit_page("MOONLIGHT");net_list_status("Wi-Fi is off");kit_help("B BACK");
    measure_end();assert(net==NET_OFF);
    first_picture_capture();return 0;
}
