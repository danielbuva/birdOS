/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Files movement and footer, invented in-memory rows only. */
#define main files_program_main
#define fstatvfs fixture_statvfs
#ifdef FILES_REDRAW_COUNT
#define kit_status counted_status
#endif
#include "../../../apps/files/files.c"
#undef main
#undef fstatvfs
#undef kit_status
#include <assert.h>

static unsigned status_calls;
#ifdef FILES_REDRAW_COUNT
void kit_status(const char *text);
void counted_status(const char *text) {++status_calls;kit_status(text);}
#endif
int fixture_statvfs(int fd,struct statvfs *info) {
    (void)fd;memset(info,0,sizeof(*info));info->f_bavail=1024;info->f_frsize=4096;return 0;
}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
#define FIRST_PICTURE_EXISTING_MARKERS
#include "first-picture-fixture.h"

enum {PLAIN,MARKED,HELD,CLAMP,MODES};
static struct entry original[12];
static char labels[12][80];

static void prepare(int mode,int selected)
{
    for(int i=0;i<12;i++) {
        snprintf(labels[i],sizeof(labels[i]),"Original item %02d.txt",i);
        if(i==3 || i==6) snprintf(labels[i],sizeof(labels[i]),"Original long document name for ordinary status display %02d.txt",i);
        original[i]=(struct entry){.name=labels[i],.size=1024+i,.time=1700000000+i*3600,
                                   .folder=i==4,
                                   .marked=mode==MARKED && (i==1 || i==7)};
    }
    entries=original;entry_count=12;held_count=mode==HELD?2:0;
    strcpy(here,"MEDIA/Original");
    list=(struct kit_list){.count=12,.selected=selected,.label=row_label,.value=row_value};
    draw();status_calls=0;
}

static void move(struct kit_event e,int optimized)
{
    if(optimized) assert(list_motion(e));
    else {assert(kit_list_event(&list,e));status_count(marked());}
}

#ifdef FILES_REDRAW_COUNT
static void label_reference(void)
{
    const int lengths[]={1,80,255,297,298,299,300,320};
    char name[321],expected[300];
    struct entry one={.name=name};
    entries=&one;
    for(unsigned n=0;n<sizeof(lengths)/sizeof(*lengths);n++) {
        memset(name,'A',lengths[n]);name[lengths[n]]=0;
        for(int mark=0;mark<2;mark++)for(int folder=0;folder<2;folder++) {
            one.marked=mark;one.folder=folder;
            snprintf(expected,sizeof(expected),"%s%s%s",mark?"* ":"",name,folder?"/":"");
            assert(!strcmp(row_label(NULL,0),expected));
        }
    }
}
#endif

int main(int argc,char **argv)
{
#ifdef BIRD_FIRST_PICTURE
    assert(argc==2);
    first_picture_begin(argv[1]);
    kit_open_inside(wait_one,NULL);
    prepare(PLAIN,0);
    measure_end();
    assert(list.selected==0 && entry_count==12);
    first_picture_capture();
    return 0;
#endif
    kit_open_inside(wait_one,NULL);
    if(argc==4) {
        int mode=!strcmp(argv[1],"marked")?MARKED:!strcmp(argv[1],"held")?HELD:!strcmp(argv[1],"clamp")?CLAMP:PLAIN;
        prepare(mode,mode==CLAMP?11:0);
        struct kit_event e={mode==CLAMP?KIT_REPEAT:KIT_PRESS,KIT_DOWN};
        int optimized=!strcmp(argv[2],"new");
        measure_begin();move(e,optimized);measure_end();
        assert(list.selected==(mode==CLAMP?11:1));
        FILE *out=fopen(argv[3],"wb");assert(out);
        assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
        assert(!fclose(out));return 0;
    }
    assert(argc==1);
#ifdef FILES_REDRAW_COUNT
    label_reference();
#endif
    static uint32_t saved[KIT_W*KIT_H];
    for(int mode=0;mode<MODES;mode++) {
        unsigned old=0,next=0;
        for(int i=0;i<20;i++) {
            int start=mode==CLAMP?11:i%12;
            struct kit_event e={mode==CLAMP?KIT_REPEAT:KIT_PRESS,KIT_DOWN};
            prepare(mode,start);move(e,0);old+=status_calls;
            int selected=list.selected,top=list.top;
            memcpy(saved,kit_canvas(),sizeof(saved));
            prepare(mode,start);move(e,1);next+=status_calls;
            assert(list.selected==selected && list.top==top && held_count==(mode==HELD?2:0));
            assert(marked()==(mode==MARKED?2:0));
            if(memcmp(saved,kit_canvas(),sizeof(saved))) {
                fprintf(stderr,"Files frame differs: mode=%d start=%d\n",mode,start);return 1;
            }
        }
#ifdef FILES_REDRAW_COUNT
        assert(old==20 && next==(mode==PLAIN?20:0));
#endif
        printf("Files %dx%d mode=%d: 20 exact frames, status redraws %u -> %u\n",KIT_W,KIT_H,mode,old,next);
    }
    return 0;
}
