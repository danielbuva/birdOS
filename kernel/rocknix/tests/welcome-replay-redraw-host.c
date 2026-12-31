/* Q9s: ordinary Replay intro reference pages only, no greeting/startup/voice. */
#define main welcome_program_main
#include "../../../apps/welcome/welcome.c"
#undef main
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
int main(int argc,char **argv)
{
    assert(argc==4);
    bool next=!strcmp(argv[1],"next");
    bool complete=!strcmp(argv[1],"all-next")||!strcmp(argv[1],"all-back");
    int before=next||!strcmp(argv[1],"all-next")?0:1,after=1-before;
    assert(next||complete||!strcmp(argv[1],"back"));
    parts=complete?"wifi,bluetooth,books,store,sharing,wifi-update,scraper":"";
    kit_open_inside(idle,NULL);
    again_picture(before);
    measure_begin();again_picture(after);measure_end();
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof saved);
    again_picture(after);
    assert(!memcmp(saved,kit_canvas(),sizeof saved));
    FILE *out=fopen(argv[3],"wb");assert(out);
    assert(fwrite(saved,1,sizeof saved,out)==sizeof saved && !fclose(out));
    return 0;
}
