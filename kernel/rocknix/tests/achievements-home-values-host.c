/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual local home display with fictional counters only. No card, login,
 * account credential, service, worker or network action is entered. */
#include "../../../apps/achievements/screen.c"
#include <assert.h>
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
static struct kit_event idle(int limit,void *data)
{(void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};}
static const struct example {
    const char *name;
    bool on, account;
    size_t waiting;
    int games;
    bool move;
} cases[]={
    {"signed-out-first",false,false,0,0,false},
    {"signed-out-move",false,false,0,0,true},
    {"account-only-first",false,true,10,0,false},
    {"account-only-move",false,true,10,0,true},
    {"reauth-first",true,false,9,1,false},
    {"reauth-move",true,false,9,1,true},
    {"summary-empty-first",true,true,0,0,false},
    {"summary-empty-move",true,true,0,0,true},
    {"summary-small-first",true,true,3,7,false},
    {"summary-small-move",true,true,3,7,true},
    {"summary-large-first",true,true,123456,123456,false},
    {"summary-large-move",true,true,123456,123456,true},
};
static void setup(const struct example *e,struct kit_list *list)
{
    memset(&me,0,sizeof me);
    me.on=e->on;me.account=e->account;me.waiting=e->waiting;game_count=e->games;
    strcpy(me.user,"Original Fictional Player");strcpy(me.score,"120");
    *list=(struct kit_list){.label=home_label,.value=home_value,.y=160};
    kit_open_inside(idle,NULL);
    if(e->move)home_picture(list);
}

static void verify(const struct example *e,const struct kit_list *list)
{
    assert(me.on==e->on && me.account==e->account && me.waiting==e->waiting && game_count==e->games);
    assert(list->selected==(e->move?1:0));
    static const int counts[]={2,3,4,5};
    assert(list->count==counts[2*me.on+me.account]);
    for(int i=0;i<list->count;i++) {
        const char *value=home_value(NULL,i);
        char expected[32];
        if(rows[i]==SYNC_ROW && me.waiting) {
            snprintf(expected,sizeof expected,"%zu waiting",me.waiting);
            assert(value && !strcmp(value,expected));
        } else if(rows[i]==GAMES_ROW) {
            snprintf(expected,sizeof expected,"%d",game_count);
            assert(value && !strcmp(value,expected));
        } else assert(value==NULL);
    }
}
static void render(const struct example *e,bool measured)
{
    struct kit_list list;
    setup(e,&list);
    if(measured)measure_begin();
    if(e->move)assert(kit_list_event(&list,(struct kit_event){KIT_PRESS,KIT_DOWN}));
    else home_picture(&list);
    if(measured)measure_end();
    verify(e,&list);
    static uint32_t saved[KIT_W*KIT_H];
    memcpy(saved,kit_canvas(),sizeof saved);
    home_picture(&list);verify(e,&list);
    assert(!memcmp(saved,kit_canvas(),sizeof saved));
}
/* Local counts are nonnegative, as in load(). Verify every decimal
 * transition in the ordinary range, plus the existing large fixture. */
static void ordinary_counts(void)
{
    rows[0]=GAMES_ROW;rows[1]=SYNC_ROW;
    for(size_t n=0;n<=10000;n++) {
        char expected[32];
        game_count=(int)n;me.waiting=n;
        snprintf(expected,sizeof expected,"%d",game_count);
        assert(!strcmp(home_value(NULL,0),expected));
        if(n) {
            snprintf(expected,sizeof expected,"%zu waiting",me.waiting);
            assert(!strcmp(home_value(NULL,1),expected));
        } else assert(home_value(NULL,1)==NULL);
    }
    puts("PASS 20002 ordinary local count values");
}

int main(int argc,char **argv)
{
    if(argc==4){
        for(size_t i=0;i<sizeof(cases)/sizeof(*cases);i++)if(!strcmp(argv[1],cases[i].name)){
            render(&cases[i],true);FILE *out=fopen(argv[3],"wb");assert(out);
            assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H&&!fclose(out));return 0;
        }
        return 2;
    }
    assert(argc==1);
    ordinary_counts();
    for(size_t i=0;i<sizeof(cases)/sizeof(*cases);i++)render(&cases[i],false);
    printf("Achievements home values %dx%d: %zu exact fictional renders and local counts\n",KIT_W,KIT_H,sizeof(cases)/sizeof(*cases));
    return 0;
}
