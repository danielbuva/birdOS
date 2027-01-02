/* Q6a: count actual title comparisons in ordinary in-memory journals. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "../../../apps/kit/bird-kit.h"
static unsigned long title_compares, boot_compares;

#ifndef NO_COUNT
static int counted_compare(const char *a,const char *b)
{
    if(a[0]=='/' && b[0]=='/')title_compares++;
    else if(strlen(a)==8 && strlen(b)==8)boot_compares++;
    return strcmp(a,b);
}
#define strcmp counted_compare
#endif
#include "history.h"
#undef strcmp

static void run(unsigned sessions,unsigned names,unsigned steps)
{
    struct history h={0};
    h.play_count=sessions;
    h.count=(size_t)sessions*(steps+1);
    h.plays=calloc(sessions,sizeof *h.plays);
    h.marks=calloc(h.count,sizeof *h.marks);
    assert(h.plays&&h.marks);
    for(unsigned i=0;i<sessions;i++){
        struct play *p=h.plays+i;
        snprintf(p->boot,sizeof p->boot,"%08x",i+1);
        p->from=0;p->to=300*(long)steps;
        char title[128];snprintf(title,sizeof title,"/storage/roms/GB/Original %03u.gb",i%names);
        p->path=strdup(title);assert(p->path);
        for(unsigned j=0;j<=steps;j++){
            struct mark *m=h.marks+(size_t)i*(steps+1)+j;
            m->type='a';m->state='d';m->percent=90-(int)j;
            memcpy(m->boot,p->boot,sizeof m->boot);
            m->up=(long)j*300;m->epoch=1760000000LL+(long long)i*86400+m->up;
        }
    }
    unsigned long prior=title_compares, prior_boot=boot_compares;
#ifdef TIME_SUM
    struct timespec start,finish;
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&start);
#endif
    history_sum(&h);
#ifdef TIME_SUM
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&finish);
    long ns=(finish.tv_sec-start.tv_sec)*1000000000L+finish.tv_nsec-start.tv_nsec;
    printf("sum_ns=%ld ",ns);
#endif
    unsigned long compares=title_compares-prior, boots=boot_compares-prior_boot;
    unsigned expected_titles=names<MAX_TITLES?names:MAX_TITLES;
    assert(h.title_count==(int)expected_titles && h.play_count==0 && !h.plays);
    assert(!h.menu.seconds && !h.asleep.seconds);
    long expected_recent=(long)sessions*steps*300;
    if(expected_recent>RECENT_SECONDS)expected_recent=RECENT_SECONDS;
    assert(h.games.seconds==expected_recent && h.games.percent==expected_recent/300);
    for(unsigned t=0;t<expected_titles;t++){
        unsigned name=(sessions-1-t)%names,repeats=0;
        for(unsigned i=0;i<sessions;i++)repeats+=i%names==name;
        char path[128];snprintf(path,sizeof path,"/storage/roms/GB/Original %03u.gb",name);
        assert(!strcmp(path,h.titles[t].path));
        assert(h.titles[t].use.seconds==(long)repeats*steps*300 && h.titles[t].use.percent==(int)(repeats*steps));
        free((void*)h.titles[t].path);
    }
    free(h.marks);
    printf("%u sessions/%u titles/%u steps: %lu title comparisons, %lu boot comparisons, exact totals\n",sessions,names,steps,compares,boots);
#ifndef REPORT_ONLY
    /* At most one scan per ordinary play, not every battery interval. */
    assert(compares<=(unsigned long)sessions*expected_titles);
    if(names==64)assert(compares==2016);
    assert(boots <= (unsigned long)sessions*steps*3+sessions*(sessions+1)/2);
#endif
}
/* Normal starts, stops, menu gaps and an active game across two boots.
 * The reverse cursor must retain the ended session until its interval. */
static void run_gaps(void)
{
    struct play plays[]={
        {.boot="00000001",.from=100,.to=400},
        {.boot="00000001",.from=500,.to=800},
        {.boot="00000001",.from=900,.to=1100},
        {.boot="00000002",.from=100,.to=300},
        {.boot="00000002",.from=400,.to=600},
        {.boot="00000002",.from=800,.to=-1},
    };
    struct history h={.plays=plays,.play_count=6};
    size_t end=h.play_count;
    unsigned long prior=boot_compares;
    unsigned count=0;
    for(int boot=1;boot>=0;boot--){
        end=h.play_count;
        for(long up=1300;up>=0;up-=10){
            int expected=-1;
            for(int p=boot*3;p<boot*3+3;p++)
                if(plays[p].from<=up && (plays[p].to<0 || up<=plays[p].to))
                    expected=p;
            struct play *found=history_game(&h,plays[boot*3].boot,up,&end);
            assert(found==(expected<0?NULL:plays+expected));
            count++;
        }
    }
    unsigned long boots=boot_compares-prior;
    printf("%u game/menu points: %lu boot comparisons, exact matches\n",count,boots);
#ifndef REPORT_ONLY
    assert(boots <= 282);
#endif
}
int main(void){run(64,64,16);run(64,16,16);run(140,140,4);run_gaps();return 0;}
