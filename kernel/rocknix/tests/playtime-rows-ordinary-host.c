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
    free(rows.at);free(past.at);free(played.at);
    puts("Playtime rows: exact sorted game, system, week and month aggregates across two fictional people");
    return 0;
}
