/* Prepared original ordinary channel model; actual group screen to first wait. */
#define _GNU_SOURCE
#include <assert.h>
#include <inttypes.h>
#include "../../../apps/kit/bird-kit.h"
static struct kit_event wait_fixture(int timeout);
#define main tv_program_main
#define kit_wait_press wait_fixture
#include TV_APP_SOURCE
#undef main
#undef kit_wait_press
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
static struct tv_channel channels[10002];
static struct tv_group groups[5];
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static struct kit_event wait_fixture(int timeout)
{
    assert(timeout==-1);
    measure_end();
    FILE *f=fopen("route.raw","wb");assert(f);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,f)==(size_t)KIT_W*KIT_H);
    assert(!fclose(f));
    return (struct kit_event){KIT_PRESS,KIT_B};
}
int main(int argc,char **argv)
{
    assert(argc==2||argc==3);
    int group=atoi(argv[1]);
    int count=group>=5?4:10002;
    if(group>=5)group-=4;
    assert(group==-1||(group>0&&group<=4));
    static const char bytes[]="Original Channel\0https://fixture.invalid/channel";
    strcpy(favorites_dir,"empty");
    for(int i=0;i<count;i++){
        int g=count==4?i+1:i<24?1:i==24||i==5000?2:i==10001?4:3;
        channels[i].group=g;
        channels[i].name=(struct tv_text){0,16};
        channels[i].url=(struct tv_text){17,sizeof(bytes)-18};
        groups[g].channels++;
    }
    list=(struct tv_list){.text=bytes,.size=sizeof(bytes),.channel=channels,.channels=count,.groups=4,.group=groups};
    kit_open_inside(wait_one,NULL);
    measure_begin();
    assert(channel_list("TV / GROUPS",group,argc==3?argv[2]:NULL));
}
