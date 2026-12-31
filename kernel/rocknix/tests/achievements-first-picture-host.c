/* V3: actual signed-out summary, no account, data or service. */
#include "../../../apps/achievements/screen.c"
#include <assert.h>
#include "first-picture-fixture.h"
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==2 && !me.account && !me.on && game_count==0);
    struct kit_list list={.label=home_label,.value=home_value,.y=160};
    first_picture_begin(argv[1]);
    kit_open_inside(idle,NULL);home_picture(&list);
    measure_end();
    assert(list.count==2 && list.selected==0 && !me.account && !me.on);
    first_picture_capture();return 0;
}
