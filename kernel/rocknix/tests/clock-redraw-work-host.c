/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual date/time editor painter, original in-memory fields only. */
#define main clock_program_main
#include "../../../apps/clock/clock.c"
#undef main
#include <assert.h>

static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
static struct field f[3];
static int selected,count;
static void prepare(int kind,int at,int edge)
{
    const struct field date[]={{2027,2026,2099,4,"-"},{3,1,12,2,"-"},{14,1,31,2,""}};
    const struct field time[]={{12,0,23,2,":"},{15,0,59,2,""}};
    count=kind?2:3;memcpy(f,kind?time:date,count*sizeof(*f));
    if(edge==1)f[at].value=f[at].first;
    if(edge==2)f[at].value=f[at].last;
    selected=at;
    kit_page(kind?"TIME":"DATE");kit_status(kind?"HOURS FROM 00 TO 23":"YEAR, MONTH, DAY");
    kit_help("A SAVE   B CANCEL   DPAD CHANGE");fields_draw(f,count,selected,190,9);
}
static void move(struct kit_event e,int optimized)
{
    if(optimized)fields_move(f,count,&selected,e);
    else {
        assert(fields_event(f,count,&selected,e));
        fields_draw(f,count,selected,190,9);
    }
}
int main(int argc,char **argv)
{
    kit_open_inside(wait_one,NULL);
    if(argc==4) {
        int kind=strncmp(argv[1],"time",4)==0;
        struct kit_event e={KIT_PRESS,strstr(argv[1],"move")?KIT_RIGHT:KIT_UP};
        /* Decode the host fixture selector before measuring the actual press. */
        int optimized=!strcmp(argv[2],"new");
        prepare(kind,0,0);
        measure_begin();move(e,optimized);measure_end();
        FILE *out=fopen(argv[3],"wb");assert(out);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        assert(!fclose(out));return 0;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    unsigned cases=0;
    const int codes[]={KIT_UP,KIT_DOWN,KIT_LEFT,KIT_RIGHT};
    for(int kind=0;kind<2;kind++)for(int at=0;at<(kind?2:3);at++)
        for(int edge=0;edge<3;edge++)for(int c=0;c<4;c++)for(int r=0;r<2;r++) {
            struct kit_event e={r?KIT_REPEAT:KIT_PRESS,codes[c]};
            prepare(kind,at,edge);move(e,0);int wanted=selected;
            int values[3]={f[0].value,f[1].value,f[2].value};
            memcpy(saved,kit_canvas(),sizeof(saved));
            prepare(kind,at,edge);move(e,1);
            assert(wanted==selected);
            for(int i=0;i<count;i++)assert(f[i].value==values[i]);
            if(memcmp(saved,kit_canvas(),sizeof(saved))) {
                fprintf(stderr,"Clock differs kind=%d at=%d edge=%d code=%d repeat=%d\n",kind,at,edge,c,r);return 1;
            }
            cases++;
        }
    printf("Clock %dx%d: %u exact frame/state comparisons\n",KIT_W,KIT_H,cases);
    return 0;
}
