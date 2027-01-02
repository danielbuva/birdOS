/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original in-memory channel names; no player, service, writes or network. */
#define _GNU_SOURCE
#include <assert.h>
#include <inttypes.h>
#include "../../../apps/kit/bird-kit.h"
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static struct kit_event wait_fixture(int timeout);
#ifdef COUNT_VISITS
static unsigned visits;
#endif
#define main tv_program_main
#define kit_wait_press wait_fixture
#ifndef TV_APP_SOURCE
#define TV_APP_SOURCE "../../../apps/tv/app.c"
#endif
#include TV_APP_SOURCE
#undef main
#undef kit_wait_press

static int presses, wait_count;
static FILE *output;
static struct kit_event wait_fixture(int timeout)
{
    assert(timeout==-1);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,output)==(size_t)KIT_W*KIT_H);
    ++wait_count;
    if(wait_count<=presses)return (struct kit_event){KIT_PRESS,KIT_DOWN};
    return (struct kit_event){KIT_PRESS,KIT_B};
}
static void check(int group,const char *word,int expected)
{
    struct kit_list rows={.label=channel_label,.value=channel_value};
#ifdef COUNT_VISITS
    visits=0;
#endif
    assert(select_rows(&rows,group,word));
    int count=0;
    for(int i=0;i<list.channels;i++)
        if((group<0||list.channel[i].group==group)&&(!word||tv_match(&list,&list.channel[i],word))) {
            assert(count<rows.count);
            assert(row_channel(&list,rows.data,count)==&list.channel[i]);
            count++;
        }
    assert(rows.count==expected && count==expected);
    if(group>0&&!word)assert(list.group[group].channels==expected);
#ifdef COUNT_VISITS
    printf("group=%d search=%s matches=%d visits=%u\n",group,word?word:"-",count,visits);
#endif
    free(rows.data);
}
int main(int argc,char **argv)
{
    assert(argc==3);
    output=fopen(argv[1],"w+b");assert(output);
    assert(strlen(argv[2])<sizeof(favorites_dir));strcpy(favorites_dir,argv[2]);
    kit_open_inside(wait_one,NULL);
    char *playlist=NULL;size_t size=0;
    FILE *text=open_memstream(&playlist,&size);assert(text);
    fputs("#EXTM3U\n",text);
    for(int i=0;i<10002;i++) {
        const char *group=i<24?"First":i==24||i==5000?"Scattered":i==10001?"Last":"Rest";
        fprintf(text,"#EXTINF:-1 group-title=\"%s\",Original %s %05d\nhttps://fixture.invalid/%d\n",group,group,i,i);
    }
    assert(!fclose(text));
    assert(tv_list_parse(&list,playlist,size));
    assert(list.channels==10002 && list.groups==4);
    check(1,NULL,24);check(2,NULL,2);check(3,NULL,9975);check(4,NULL,1);
    check(-1,"ScAtTeReD",2);check(1,"First",24);check(2,"05000",1);check(-1,NULL,10002);
    for(int group=1;group<=4;group++){
        wait_count=0;
        presses=group==1?12:group==2?1:0;
        assert(channel_list("TV / GROUPS",group,NULL));
        assert(wait_count==presses+1);
    }
    /* Independent full-scan order, redrawn with the normal kit for each
     * observed press. Compare the actual channel_list output frame by frame. */
    rewind(output);
    static uint32_t frame[KIT_W*KIT_H];
    for(int group=1;group<=4;group++) {
        struct kit_list reference={.label=channel_label,.value=channel_value};
        uint32_t *indices=malloc((size_t)list.channels*sizeof(*indices));assert(indices);
        reference.data=indices;
        for(int i=0;i<list.channels;i++)
            if(list.channel[i].group==group)indices[reference.count++]=(uint32_t)i;
        kit_page("TV / GROUPS");kit_list_draw(&reference);
        kit_help("A WATCH   Y FAVORITE   B BACK");
        presses=group==1?12:group==2?1:0;
        for(int i=0;i<=presses;i++) {
            kit_status("");
            assert(fread(frame,4,(size_t)KIT_W*KIT_H,output)==(size_t)KIT_W*KIT_H);
            assert(!memcmp(frame,kit_canvas(),sizeof(frame)));
            if(i<presses)assert(kit_list_event(&reference,(struct kit_event){KIT_PRESS,KIT_DOWN}));
        }
        free(indices);
    }
    assert(fgetc(output)==EOF);
    assert(!fclose(output));
    tv_list_close(&list);free(playlist);
    /* A new list starts over; both valid group spelling forms refer to the
     * same group, even with another category and an ungrouped channel between. */
    const char replacement[]=
        "#EXTM3U\n#EXTINF:-1 group-title=\"New\",First\nhttps://fixture.invalid/first\n"
        "#EXTINF:-1 group-title=\"Other\",Second\nhttps://fixture.invalid/second\n"
        "#EXTINF:-1,Third\nhttps://fixture.invalid/third\n"
        "#EXTINF:-1,Fourth\n#EXTGRP:New\nhttps://fixture.invalid/fourth\n";
    assert(tv_list_parse(&list,replacement,sizeof(replacement)-1));
    assert(list.channels==4 && list.groups==2);
    check(1,NULL,2);check(2,NULL,1);check(0,NULL,1);check(-1,NULL,4);
    tv_list_close(&list);
    return 0;
}
