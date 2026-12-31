/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original records shared by Playtime's ordinary row and press tests. */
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

static void fixture_totals(void)
{
    totals.titles.at=titles; totals.titles.n=sizeof(titles)/sizeof(*titles);
    totals.title_days.at=title_days; totals.title_days.n=sizeof(title_days)/sizeof(*title_days);
    totals.days.at=days; totals.days.n=sizeof(days)/sizeof(*days);
    struct tm noon={.tm_year=127,.tm_mon=0,.tm_mday=4,.tm_hour=12};
    setenv("TZ","UTC",1);tzset();now_epoch=timegm(&noon);
}
