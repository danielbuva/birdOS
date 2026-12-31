/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Playtime screen aggregation, invented in-memory records only. */
#define main playtime_program_main
#include "../../../apps/playtime/screen.c"
#undef main
#include <assert.h>

static char a[]="/storage/roms/GB/Original A.gb", b[]="/storage/roms/GB/Original B.gb";
static char c[]="/storage/roms/GBA/Original C.gba", d[]="@demo /storage/roms/GB/Original A.gb";
static char e[]="@demo /storage/roms/GBA/Original D.gba";
static struct title titles[]={{.path=a,.total=700},{.path=b,.total=900},{.path=c,.total=700},
                              {.path=d,.total=300},{.path=e,.total=560}};
static struct title_day title_days[]={
    {20261227,100,a},{20261227,200,d},{20261228,300,b},{20261231,400,a},{20261231,200,c},{20261231,500,e},
    {20270101,400,b},{20270101,200,c},{20270103,300,c},{20270103,100,d},{20270104,200,a},{20270104,200,b},{20270104,60,e}};
static struct day days[]={{20261227,1000,300},{20261228,2000,300},{20261231,3000,1100},
                          {20270101,4000,600},{20270103,5000,400},{20270104,6000,460}};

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
    totals.titles.at=titles; totals.titles.n=sizeof(titles)/sizeof(*titles);
    totals.title_days.at=title_days; totals.title_days.n=sizeof(title_days)/sizeof(*title_days);
    totals.days.at=days; totals.days.n=sizeof(days)/sizeof(*days);
    struct tm noon={.tm_year=127,.tm_mon=0,.tm_mday=4,.tm_hour=12};
    setenv("TZ","UTC",1);tzset();now_epoch=timegm(&noon);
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
