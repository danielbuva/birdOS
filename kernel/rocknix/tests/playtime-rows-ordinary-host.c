/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Playtime screen aggregation, invented in-memory records only. */
#define main playtime_program_main
#include "../../../apps/playtime/screen.c"
#undef main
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

int main(void)
{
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
