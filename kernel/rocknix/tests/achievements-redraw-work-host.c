/* Q9r: actual local summary navigation, fictional display state only. */
#include "../../../apps/achievements/screen.c"
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==4);
    bool summary=!strcmp(argv[1],"summary");
    bool help=!strcmp(argv[1],"help");
    assert(summary || help || !strcmp(argv[1],"signed-out"));
    kit_open_inside(idle,NULL);
    if(summary){
        /* In-memory display state, no loaded account or credential. */
        me.on=me.account=true;strcpy(me.user,"Original Player");
        strcpy(me.score,"120");me.waiting=3;game_count=7;
    }
    struct kit_list list={.label=home_label,.value=home_value,.y=160};
    home_picture(&list);
    assert(list.count==(summary?5:2));
    if(help){
        list.selected=1;home_picture(&list);assert(rows[list.selected]==COUNTS_ROW);
    }
    measure_begin();
    if(help)what_counts();
    else assert(kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    measure_end();
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof saved);
    if(help)what_counts();else home_picture(&list);
    assert(!memcmp(saved,kit_canvas(),sizeof saved));
    assert(list.selected==1 && (summary?game_count==7:!me.on&&!me.account&&!game_count));
    FILE *f=fopen(argv[3],"wb");assert(f);
    assert(fwrite(saved,1,sizeof saved,f)==sizeof saved && !fclose(f));
    return 0;
}
