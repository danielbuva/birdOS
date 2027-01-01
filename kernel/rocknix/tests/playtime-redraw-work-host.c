/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Playtime ordinary input loop, original totals in memory only. */
#define _GNU_SOURCE
#include <assert.h>
#include "../../../apps/kit/bird-kit.h"

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static struct kit_event wait_fixture(int timeout);
#ifdef PLAYTIME_HISTORY_REFERENCE
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static bool count_history_labels;
static unsigned history_label_copies;
static int history_snprintf(char *out,size_t size,const char *format,...)
{
    if(count_history_labels&&!strcmp(format,"%s"))history_label_copies++;
    va_list args;va_start(args,format);
    int result=vsnprintf(out,size,format,args);
    va_end(args);return result;
}
#define snprintf history_snprintf
#endif
#define main playtime_program_main
#define kit_wait_press wait_fixture
#include "../../../apps/playtime/screen.c"
#undef main
#undef kit_wait_press
#undef snprintf
#include "playtime-ordinary-fixture.h"

static const struct example {
    const char *name;
    int prep[3],n,press;
    enum view view;
    enum period period;
    enum by by;
    int selected,count;
    long first;
} cases[]={
    {"move",{0},0,KIT_DOWN,GAMES,ALL,BY_DAY,1,3,900},
    {"week",{0},0,KIT_X,GAMES,WEEK,BY_DAY,0,3,700},
    {"today",{KIT_X},1,KIT_X,GAMES,TODAY,BY_DAY,0,2,200},
    {"systems",{0},0,KIT_R1,SYSTEMS,ALL,BY_DAY,0,2,1600},
    {"history",{KIT_R1},1,KIT_R1,HISTORY,ALL,BY_DAY,0,6,400},
    {"history-week",{KIT_R1,KIT_R1},2,KIT_X,HISTORY,ALL,BY_WEEK,0,3,400},
    {"history-month",{KIT_R1,KIT_R1,KIT_X},3,KIT_X,HISTORY,ALL,BY_MONTH,0,2,1300},
};
static const struct example *current;
static int waits;
static struct kit_event wait_fixture(int timeout) {
    assert(timeout==-1);
#ifdef BIRD_FIRST_PICTURE
    measure_end();
    waits++;
    first_picture_capture();
    return (struct kit_event){KIT_PRESS,KIT_B};
#endif
    int step=waits++;
    if(step<current->n)return (struct kit_event){KIT_PRESS,current->prep[step]};
    if(step==current->n) {
        measure_begin();
        return (struct kit_event){KIT_PRESS,current->press};
    }
    measure_end();
    return (struct kit_event){KIT_PRESS,KIT_B};
}
static void run_case(const struct example *e)
{
    current=e;waits=0;
    /* Fresh aggregation buffers per ordinary run, not a journal read. */
    free(rows.at);rows=(struct rows){0};
    free(past.at);memset(&past,0,sizeof(past));
    free(played.at);memset(&played,0,sizeof(played));
    person[0]=0;fixture_totals();kit_open_inside(wait_one,NULL);
    show_time();
    assert(waits==e->n+2);
    if(e->view==GAMES) {
        assert(played.n==(size_t)e->count && played.at[0].seconds==e->first);
    } else {
        assert(rows.n==(size_t)e->count && rows.at[0].seconds==e->first);
    }
}
static void reference(const struct example *e)
{
    struct kit_list list=empty_list;
    list.selected=e->selected;
    build(e->view,e->period,e->by);
    draw_view(&list,e->view,e->period,e->by,0,false);
    assert(list.count==e->count && list.selected==e->selected);
}
#ifdef PLAYTIME_FRESH_LIST_REFERENCE
/* A period can change every label, the list length and the scroll bar.
 * Start at the far end so the new view must also return to the first row. */
static void period_reference(void)
{
    static uint32_t saved[KIT_W*KIT_H];
    const int counts[]={0,1,4,7,10};
    struct row samples[10];
    struct rows prior=rows;
    rows=(struct rows){.at=samples,.cap=10};
    unsigned checks=0;
    for(unsigned a=0;a<sizeof(counts)/sizeof(*counts);a++)
        for(unsigned b=0;b<sizeof(counts)/sizeof(*counts);b++) {
            struct kit_list list=empty_list,full=empty_list;
            kit_open_inside(wait_one,NULL);
            rows.n=counts[a];
            for(int i=0;i<counts[a];i++) {
                snprintf(samples[i].label,sizeof(samples[i].label),"System %d 日本語 시간 画面",i);
                samples[i].seconds=3600L*(i+1);
            }
            if(rows.n)list.selected=counts[a]-1;
            draw_view(&list,SYSTEMS,ALL,BY_DAY,0,false);
            int x,y,w,h;
            assert(kit_damage(&x,&y,&w,&h)&&w==KIT_W&&h==KIT_H);
            rows.n=counts[b];
            for(int i=0;i<counts[b];i++) {
                snprintf(samples[i].label,sizeof(samples[i].label),"A%d",i);
                samples[i].seconds=10L*(i+1);
            }
            list.selected=list.top=0;
            draw_totals(&list,SYSTEMS,WEEK,BY_DAY,true);
            assert(kit_damage(&x,&y,&w,&h));
            if(counts[a]&&counts[b])assert(y>=list.y&&y+h<KIT_H-45);
            memcpy(saved,kit_canvas(),sizeof(saved));
            draw_view(&full,SYSTEMS,WEEK,BY_DAY,0,false);
            assert(list.top==full.top&&list.selected==full.selected&&list.count==full.count);
            assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
            checks++;
        }
    rows=prior;
    printf("PASS %u period lengths, scroll positions and complete frames\n",checks);
}

static void fresh_list_reference(void)
{
    static uint32_t saved[KIT_W*KIT_H];
    fixture_totals();
    struct row samples[8];
    struct rows original={.at=samples,.n=8,.cap=8};
    for(int i=0;i<8;i++) {
        snprintf(samples[i].label,sizeof(samples[i].label),"Original system %d",i+1);
        samples[i].seconds=60L*(i+1);
    }
    const int counts[]={1,3,6,7,8};
    unsigned checks=0;
    for(unsigned n=0;n<sizeof(counts)/sizeof(*counts);n++)
        for(int end=0;end<2;end++) {
            original.n=counts[n];
            struct kit_list before=empty_list,after;
            list_rows(&before,&original);
            before.selected=end?before.count-1:0;
            before.top=end?2:0;
            after=before;
            /* Actual view first, followed by the complete list painter
             * over the same fresh header and footer, from identical state. */
            struct rows prior=rows;
            rows=original;
            kit_open_inside(wait_one,NULL);
            draw_view(&after,SYSTEMS,ALL,BY_DAY,0,false);
            memcpy(saved,kit_canvas(),sizeof(saved));
            kit_list_draw(&before);
            assert(after.top==before.top&&after.selected==before.selected&&after.rows==before.rows&&after.y==before.y);
            assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
            rows=prior;
            checks++;
        }
    printf("PASS %u fresh-list raster/state comparisons\n",checks);
}
#endif

#ifdef PLAYTIME_HISTORY_REFERENCE
static void history_label_reference(void)
{
    fixture_totals();kit_open_inside(wait_one,NULL);
    unsigned checked=0;
    for(int profile=0;profile<2;profile++) {
        strcpy(person,profile?"demo":"");
        for(enum by by=BY_DAY;by<BYS;by++) {
            history_label_copies=0;count_history_labels=true;
            build_history(by);
            count_history_labels=false;
            assert(rows.n==past.n&&rows.n>0);
            assert(history_label_copies==0); /* no re-format of completed labels */
            for(size_t i=0;i<rows.n;i++) {
                char text[48];
                struct row reference={.seconds=past.at[i].play};
                period_text(text,sizeof(text),past.at[i].start,by);
                snprintf(reference.label,sizeof(reference.label),"%s",text);
                assert(!memcmp(&reference,&rows.at[i],sizeof(reference)));
                checked++;
            }
        }
    }
    person[0]=0;
    printf("PASS %u exact history row bytes, no repeated label copies\n",checked);
}
#endif

int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    waits=0;person[0]=0;fixture_totals();
#ifdef BIRD_PLAYTIME_LONG_FIRST
    /* Same actual draw_view with a longer original system list. */
    struct row samples[8];
    for(int i=0;i<8;i++) {
        snprintf(samples[i].label,sizeof(samples[i].label),"Original system %d",i+1);
        samples[i].seconds=60L*(i+1);
    }
    rows=(struct rows){.at=samples,.n=8,.cap=8};
    struct kit_list list=empty_list;
    list.selected=7;list.top=1;
    first_picture_begin(argv[1]);
    kit_open_inside(wait_one,NULL);
    draw_view(&list,SYSTEMS,ALL,BY_DAY,0,false);
    measure_end();
    assert(list.count==8&&list.selected==7&&list.top==1);
    first_picture_capture();
    return 0;
#endif
    first_picture_begin(argv[1]);
    kit_open_inside(wait_one,NULL);show_time();
    assert(waits==1 && played.n==3);
    return 0;
#endif
    if(argc==4) {
        for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++)if(!strcmp(argv[1],cases[i].name)) {
            run_case(&cases[i]);
            FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
            assert(!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
#ifdef PLAYTIME_FRESH_LIST_REFERENCE
    fresh_list_reference();
    period_reference();
#endif
#ifdef PLAYTIME_HISTORY_REFERENCE
    history_label_reference();
#endif
    static uint32_t saved[KIT_W*KIT_H];
    for(unsigned i=0;i<sizeof(cases)/sizeof(*cases);i++) {
        run_case(&cases[i]);memcpy(saved,kit_canvas(),sizeof(saved));
        reference(&cases[i]);assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    free(rows.at);free(past.at);free(played.at);
    printf("Playtime %dx%d: seven actual press paths, exact aggregates/full raster\n",KIT_W,KIT_H);
    return 0;
}
