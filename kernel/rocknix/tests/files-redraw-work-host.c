/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual Files movement and footer, invented in-memory rows only. */
#define main files_program_main
#define fstatvfs fixture_statvfs
#ifdef FILES_REDRAW_COUNT
#define kit_status counted_status
#define kit_status_change counted_change
#endif
#include "../../../apps/files/files.c"
#undef main
#undef fstatvfs
#undef kit_status
#undef kit_status_change
#include <assert.h>

static unsigned status_calls;
#ifdef FILES_REDRAW_COUNT
void kit_status(const char *text);
void counted_status(const char *text) {++status_calls;kit_status(text);}
void kit_status_change(const char *before,const char *text);
void counted_change(const char *before,const char *text) {++status_calls;kit_status_change(before,text);}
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
static void amount_reference(void)
{
    const unsigned long long values[]={0,1,999,1000,1001,9999,99999,999000,
        999001,999999,1000000,1000001,99123456,999999999,1000000000,~0ULL};
    for(unsigned i=0;i<sizeof(values)/sizeof(*values);i++) {
        char reference[24];
        unsigned long long n=values[i];
        if(n>=1000000000)
            snprintf(reference,sizeof(reference),kit_word("%llu.%llu GB"),n/1000000000,n/100000000%10);
        else
            snprintf(reference,sizeof(reference),"%llu %s",n>=1000000?n/1000000:(n+999)/1000,n>=1000000?"MB":"KB");
        assert(!strcmp(reference,amount(n)));
    }
}

/* Compare the whole canvas after a succession of moves and changes of
 * status. A title or a translation can be much wider than its input. */
static void footer_reference(void)
{
    static uint32_t saved[KIT_W*KIT_H];
    const char *lines[]={
        "23 Aug 2026 08:51  File 19.txt","23 Aug 2026 09:51  File 18.txt",
        "23 Aug 2026 09:51  File 18.txt","","","ASCII","SHORT","WITHIN ",
        "Lórème","Lérôme","保存先","写真","FILES","GAMES","BACK","OPEN",
        "An ordinary filename beyond the end of the available space here 1",
        "An ordinary filename beyond the end of the available space here 2",
        "XY","  ","ZZ"
    };
    for(size_t i=1;i<sizeof(lines)/sizeof(*lines);i++) {
        int x,y,w,h;
        kit_status(lines[i-1]);
        assert(kit_damage(&x,&y,&w,&h));
        kit_status_change(lines[i-1],lines[i]);
        bool painted=kit_damage(&x,&y,&w,&h);
        if(i==1)assert(painted&&x>50&&w<KIT_W/2&&y>=KIT_H-80);
        if(i==2)assert(!painted);
        memcpy(saved,kit_canvas(),sizeof(saved));
        kit_status(lines[i]);
        assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
    prepare(PLAIN,0);
    for(int i=0;i<36;i++) {
        if(i==2||i==7) {
            original[1].marked=!original[1].marked;
            kit_list_row(&list,1);
            status();
        } else if(i==12||i==19) {
            held_count=i==12?2:0;
            status();
        }
        move((struct kit_event){KIT_PRESS,i<24?KIT_DOWN:KIT_UP},1);
        memcpy(saved,kit_canvas(),sizeof(saved));
        if(held_count||marked())status_count(marked());
        else {
            const struct entry *item=&entries[list.selected];
            char stamp[32]="",expected[400];
            time_t t=item->time;
            struct tm local;
            if(!item->folder&&localtime_r(&t,&local))
                strftime(stamp,sizeof(stamp),"%e %b %Y %H:%M  ",&local);
            snprintf(expected,sizeof(expected),"%s%s",stamp,kit_text_width(item->name,3)>KIT_W-300?item->name:"");
            kit_status(expected);
        }
        assert(!memcmp(saved,kit_canvas(),sizeof(saved)));
    }
}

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
    footer_reference();
    amount_reference();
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
