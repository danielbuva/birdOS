/* Synthetic positive display snapshot, not a battery gauge or journal. */
#define main battery_program_main
#include "../../../apps/battery/battery.c"
#undef main
#include "screen-text-audit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static FILE *out;
static int audit_state;
static void capture(void) {
    screen_text_report("battery",audit_state++);
    if(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H)exit(3);
}
static unsigned note_ink(int y,int end) {
    unsigned count=0;
    for(int i=y*KIT_W;i<end*KIT_W;i++)count+=kit_canvas()[i]==KIT_QUIET;
    return count;
}
static void check_note(void) {
    if(KIT_W>=720)return;
    unsigned actual=note_ink(350,426);
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    kit_text_wrap(50,80,KIT_W-80,2,KIT_QUIET,
        "ESTIMATED FROM HOW FAST THE BATTERY DRAINED RECENTLY. THIS HANDHELD CAN'T MEASURE ITS POWER USE.");
    unsigned expected=note_ink(76,240);
    if(actual!=expected){fprintf(stderr,"note %u != %u\n",actual,expected);exit(4);}
}
int main(int argc,char **argv) {
    if(argc!=2)return 2;
    out=fopen(argv[1],"wb");if(!out)return 2;
    kit_open_inside(wait_one,NULL);
    percent=63;epoch=1800000000;
    history.games=(struct use){7200,20};history.menu=(struct use){10800,12};history.asleep=(struct use){14400,3};
    screen_text_frame("battery now");draw(NOW);capture();check_note();cable=true;screen_text_frame("battery charging");draw(NOW);capture();check_note();
    static struct mark marks[]={
        {.type='a',.boot="original",.state='d',.percent=100,.epoch=1799913600},
        {.type='a',.boot="original",.state='d',.percent=74,.epoch=1799956800},
        {.type='a',.boot="original",.state='c',.percent=63,.epoch=1800000000}};
    history.marks=marks;history.count=3;
    screen_text_frame("battery history");draw(LAST_DAY);capture();
    if(KIT_W<720){
        uint32_t *pixels=kit_canvas();
        for(int x=72;x<KIT_W-72;x++)if(pixels[380*KIT_W+x]!=KIT_PANEL)return 5;
        for(int x=KIT_W-71;x<KIT_W;x++)if(pixels[380*KIT_W+x]==KIT_PANEL)return 6;
    }
    history.title_count=2;
    history.titles[0]=(struct title_use){"/original/Original Alpha", {7200,20}};
    history.titles[1]=(struct title_use){"/original/Original Beta", {7200,10}};
    screen_text_frame("battery games");draw(GAMES);capture();
    history.title_count=0;list.label=NULL;
    screen_text_frame("battery empty");draw(GAMES);capture();
    history.title_count=1;list.label=NULL;
    history.titles[0]=(struct title_use){"/original/Original long fictional game title with a second phrase for the battery display", {7200,20}};
    screen_text_frame("battery long name");draw(GAMES);screen_text_report("battery",audit_state++);
    return fclose(out)!=0;
}
