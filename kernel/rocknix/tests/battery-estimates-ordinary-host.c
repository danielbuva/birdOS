/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual estimate formatting and ranking from fictional gauge summaries. */
#define main battery_program_main
#include "../../../apps/battery/battery.c"
#undef main
#include <assert.h>

static struct kit_event wait_one(int limit,void *data)
{
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}

int main(void)
{
    kit_open_inside(wait_one,NULL);
    assert(history_enough((struct use){1200,5}));
    assert(!history_enough((struct use){1199,5}) && !history_enough((struct use){1200,4}));
    struct use use={7200,20};
    long low,high;char text[64];
    history_lasts(use,63,&low,&high);assert(low==20618 && high==25200);
    history_range(text,sizeof(text),use,63);assert(!strcmp(text,"5 H 30 TO 7 H"));
    history_lasts(use,10,&low,&high);assert(low==3272 && high==4000);
    history_range(text,sizeof(text),use,10);assert(!strcmp(text,"ABOUT 1 H"));
    history_range(text,sizeof(text),(struct use){1200,4},63);assert(!strcmp(text,"NOT ENOUGH DATA YET"));
    const struct {long seconds;const char *text;} boundaries[]={
        {899,"UNDER 30 MIN"},{900,"30 MIN"},{2699,"30 MIN"},
        {2700,"1 H"},{4499,"1 H"},{4500,"1 H 30"}};
    for(unsigned i=0;i<sizeof(boundaries)/sizeof(*boundaries);i++) {
        history_half_hours(text,sizeof(text),boundaries[i].seconds);assert(!strcmp(text,boundaries[i].text));
    }
    history.title_count=5;
    history.titles[0]=(struct title_use){"/original/Original Slow.gb",{9600,20}};
    history.titles[1]=(struct title_use){"/original/Original Fast A.gb",{3600,12}};
    history.titles[2]=(struct title_use){"/original/Original Fast B.gb",{7200,24}};
    history.titles[3]=(struct title_use){"/original/Original Early.gb",{1199,5}};
    history.titles[4]=(struct title_use){"/original/Original Short.gb",{1200,4}};
    const char *names[]={"Original Fast A","Original Fast B","Original Slow"},*values[]={"8 H 30","8 H 30","13 H 30"};
    for(int run=0;run<2;run++) {
        list_games();assert(listed==3 && order[0]==1 && order[1]==2 && order[2]==0);
        for(int row=0;row<3;row++) {
            assert(!strcmp(game_label(NULL,row),names[row]));assert(!strcmp(game_value(NULL,row),values[row]));
        }
    }
    puts("Battery estimates: exact ordinary duration ranges, half-hour rounding and stable equal-drain order");
    return 0;
}
