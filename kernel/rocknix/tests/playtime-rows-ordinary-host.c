/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Playtime screen aggregation, invented in-memory records only. */
#define _GNU_SOURCE
#include <time.h>
static unsigned calendar_conversions;
static struct tm *counted_gmtime_r(const time_t *when,struct tm *out)
{
    calendar_conversions++;
    return gmtime_r(when,out);
}
#define gmtime_r counted_gmtime_r
#define main playtime_program_main
#include "../../../apps/playtime/screen.c"
#undef main
#undef gmtime_r
#include <assert.h>

#include "playtime-ordinary-fixture.h"

static void game_rows(enum period period,const struct played *expected,size_t n)
{
    build_totals(false,period);
    assert(played.n==n);
    for(size_t i=0;i<n;i++) {assert(!strcmp(played.at[i].path,expected[i].path));assert(played.at[i].seconds==expected[i].seconds);}
}

static void systems(enum period period,const char *first,long first_seconds,const char *second,long second_seconds)
{
    build_totals(true,period);
    assert(rows.n==2 && !strcmp(rows.at[0].label,first) && rows.at[0].seconds==first_seconds);
    assert(!strcmp(rows.at[1].label,second) && rows.at[1].seconds==second_seconds);
}

static void periods(enum by by,const struct past *expected,size_t n)
{
    build_past(by);assert(past.n==n);
    for(size_t i=0;i<n;i++) {assert(past.at[i].start==expected[i].start);assert(past.at[i].play==expected[i].play);assert(past.at[i].screen==expected[i].screen);}
}

static void first_person(void)
{
    const struct played all[]={{b,900},{a,700},{c,700}}, week[]={{c,700},{a,600},{b,600}}, today[]={{a,200},{b,200}};
    game_rows(ALL,all,3);game_rows(WEEK,week,3);game_rows(TODAY,today,2);
    systems(ALL,"GB",1600,"GBA",700);systems(WEEK,"GB",1200,"GBA",700);
    const struct past months[]={{20270101,1300,15000},{20261201,1000,6000}};
    const struct past weeks[]={{20270104,400,6000},{20261228,1800,14000},{20261221,100,1000}};
    periods(BY_MONTH,months,2);periods(BY_WEEK,weeks,3);
}

static void ordinary_weekdays(void)
{
    static const char *const days[]={"SUN","MON","TUE","WED","THU","FRI","SAT"};
    unsigned checked=0;
    /* Valid ordinary calendar dates only, beginning at Playtime's plausible
     * date floor. Use the old UTC day conversion as the reference. */
    for(long n=day_number(20260101),end=day_number(20991231);n<=end;n++) {
        struct tm tm=day_tm(n);
        int date=number_date(n),monday=number_date(n-(tm.tm_wday+6)%7);
        calendar_conversions=0;
        assert(period_start(date,BY_WEEK)==monday&&calendar_conversions==1);
        assert(period_start(date,BY_DAY)==date);
        assert(period_start(date,BY_MONTH)==date/100*100+1);
        char text[48],reference[48];
        const char *month=kit_word(month_names[date/100%100-1]);
        if(month_first())
            snprintf(reference,sizeof(reference),"%s, %s %d, %d",days[tm.tm_wday],month,date%100,date/10000);
        else
            snprintf(reference,sizeof(reference),"%s %d %s %d",kit_word(days[tm.tm_wday]),date%100,month,date/10000);
        calendar_conversions=0;
        period_text(text,sizeof(text),date,BY_DAY);
        assert(!strcmp(text,reference)&&calendar_conversions==0);
        checked++;
    }
    printf("PASS %u ordinary weekday/date/label comparisons with no redundant conversion\n",checked);
}

/* The old aggregation, including independent screen-only accounting.
 * Count real UTC conversions; exact period rows are compared for both profiles
 * with chronological and mixed (clock-adjusted) original date sequences. */
static void reference_past(enum by by)
{
    past.n=0;
    for(size_t i=0;i<totals.title_days.n;i++) {
        const struct title_day *d=&totals.title_days.at[i];
        if(!mine(d->path))continue;
        int start=period_start(d->date,by);
        struct past *p=past_of(start);
        if(!p) {
            PUSH(past,((struct past){start,0,0}));
            p=&past.at[past.n-1];
        }
        p->play+=d->seconds;
    }
    for(size_t i=0;i<totals.days.n;i++) {
        const struct day *d=&totals.days.at[i];
        struct past *p=d->date?past_of(period_start(d->date,by)):NULL;
        if(p)p->screen+=d->screen;
    }
    if(past.n)qsort(past.at,past.n,sizeof(*past.at),newest_first);
}

static void long_history(void)
{
    enum { DAYS=366, GAMES=4, COUNT=DAYS*GAMES };
    struct title_day records[COUNT];
    struct day screen[DAYS];
    struct past expected[DAYS];
    char *paths[]={a,b,c,e};
    long start=day_number(20280101);
    unsigned checked=0;
    for(int mixed_dates=0;mixed_dates<2;mixed_dates++) {
        size_t n=0;
        for(int i=0;i<DAYS;i++) {
            int offset=mixed_dates?(i%2?DAYS-1-i/2:i/2):i;
            int date=number_date(start+offset);
            screen[i]=(struct day){date,3600L+i,0};
            if(i%7==0)continue; /* screen use without games */
            for(int j=0;j<GAMES;j++)
                records[n++]=(struct title_day){date,60+j*31,paths[j]};
        }
        totals.title_days.at=records; totals.title_days.n=n;
        totals.days.at=screen; totals.days.n=DAYS;
        for(int profile=0;profile<2;profile++) {
            strcpy(person,profile?"demo":"");
            for(enum by by=BY_DAY;by<BYS;by++) {
                calendar_conversions=0;
                reference_past(by);
                unsigned before=calendar_conversions;
                size_t count=past.n;
                assert(count<=DAYS);
                memcpy(expected,past.at,count*sizeof(*expected));
                calendar_conversions=0;
                build_past(by);
                assert(past.n==count);
                for(size_t i=0;i<count;i++) {
                    assert(past.at[i].start==expected[i].start);
                    assert(past.at[i].play==expected[i].play);
                    assert(past.at[i].screen==expected[i].screen);
                }
                assert(calendar_conversions<=before);
                if(!profile&&by==BY_WEEK) {
                    assert(calendar_conversions<before);
                    printf("PASS %s weekly history UTC conversions %u -> %u\n",
                           mixed_dates?"mixed":"chronological",before,calendar_conversions);
                }
                checked+=count;
            }
        }
    }
    printf("PASS %u exact long-history period rows across two profiles and two date orders\n",checked);
    fixture_totals();person[0]=0;
}

int main(void)
{
    ordinary_weekdays();
    fixture_totals();
    first_person();
    strcpy(person,"demo");
    const char *other=e+6;
    const struct played all[]={{other,560},{a,300}}, week[]={{other,560},{a,100}}, today[]={{other,60}};
    game_rows(ALL,all,2);game_rows(WEEK,week,2);game_rows(TODAY,today,1);
    systems(ALL,"GBA",560,"GB",300);
    const struct past months[]={{20270101,160,15000},{20261201,700,6000}};
    const struct past weeks[]={{20270104,60,6000},{20261228,600,14000},{20261221,200,1000}};
    periods(BY_MONTH,months,2);periods(BY_WEEK,weeks,3);
    person[0]=0;first_person();
    long_history();
    free(rows.at);free(past.at);free(played.at);
    puts("Playtime rows: exact sorted game, system, week and month aggregates across two fictional people");
    return 0;
}
