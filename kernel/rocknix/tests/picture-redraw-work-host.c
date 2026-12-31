/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Ordinary option-list movement, actual app and kit. The reference is the old
 * event path (incremental list paint followed by draw). No setting is changed. */
#define main picture_program_main
#include "../../../apps/picture/picture.c"
#undef main
#include <assert.h>

static unsigned value_calls;
static const char *count_page(void *data,int row) {++value_calls;return page_value(data,row);}
static const char *count_game(void *data,int row) {++value_calls;return one_value(data,row);}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"

static struct kit_list *prepare(int kind,int selected)
{
    open_row=1;
    if(kind==0) {at=PAGE;page=picture_options();page.value=count_page;page.selected=selected;}
    else {at=GAME;games_list.selected=0;game_page=picture_game_options();game_page.value=count_game;game_page.selected=selected;}
    draw("");value_calls=0;
    return kind==0?&page:&game_page;
}

static void move(struct kit_list *here,struct kit_event e,int optimized)
{
    if(optimized) assert(picture_move(here,e));
    else {assert(kit_list_event(here,e));draw("");}
}

int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
#endif
    kit_open_inside(wait_one,NULL);
    for(int i=0;i<ALL;i++) if(!strcmp(all[i].folder,"ARDUBOY"))shown[0]=i;
    systems=1;
    now.data="arduboy.ratio=full\narduboy.integerscale=1\narduboy.smooth=1\n";
    usual.data="";look.data="glow scanlines ARDUBOY\n";
    static char *original_games[]={"Original game"};
    games=original_games;game_count=1;
    games_list=(struct kit_list){.count=game_count,.label=game_label,.value=game_value};
#ifdef BIRD_FIRST_PICTURE
    at=SYSTEMS;
    list=(struct kit_list){.count=systems+1,.label=list_label,.value=list_value};
#if KIT_NARROW || KIT_TALL
    list.stack_long_value=true;
#endif
    draw("");
    measure_end();
    assert(list.selected==0 && list.count==2);
    first_picture_capture();
    return 0;
#endif
    if(argc==4) {
        int kind=!strcmp(argv[1],"game"),optimized=!strcmp(argv[2],"new");
        struct kit_list *here=prepare(kind,0);
        /* Count the ordinary uninstrumented row callbacks in the guest. */
        here->value=kind?one_value:page_value;
        measure_begin();move(here,(struct kit_event){KIT_PRESS,KIT_DOWN},optimized);measure_end();
        assert(here->selected==1);
        FILE *out=fopen(argv[3],"wb");assert(out);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        assert(!fclose(out));return 0;
    }
    assert(argc==1);
    static uint32_t saved[KIT_W*KIT_H];
    unsigned total_old=0,total_new=0,cases=0;
    for(int kind=0;kind<2;kind++) {
        int n=kind?LOOKS:ROWS;
        for(int selected=0;selected<n;selected++)for(int repeat=0;repeat<2;repeat++)for(int up=0;up<2;up++) {
            struct kit_event e={repeat?KIT_REPEAT:KIT_PRESS,up?KIT_UP:KIT_DOWN};
            struct kit_list *here=prepare(kind,selected);
            move(here,e,0);unsigned old=value_calls;int expected=here->selected,top=here->top;
            memcpy(saved,kit_canvas(),sizeof(saved));
            here=prepare(kind,selected);move(here,e,1);
            assert(here->selected==expected && here->top==top);
            if(memcmp(saved,kit_canvas(),sizeof(saved))) {
                fprintf(stderr,"picture frame differs: kind=%d, start=%d, repeat=%d, up=%d\n",kind,selected,repeat,up);
                return 1;
            }
            assert(value_calls<old);total_old+=old;total_new+=value_calls;cases++;
        }
    }
    printf("Picture %dx%d: %u exact frame/state comparisons, value callbacks %u -> %u\n",KIT_W,KIT_H,cases,total_old,total_new);
    return 0;
}
