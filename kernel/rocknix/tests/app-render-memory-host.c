/* Q2: repeated positive native render/return routes; no shell, decoder,
 * worker, file action, actual notes, input or device. */
#define _GNU_SOURCE
#include "host-resource-sample.h"
#define main app_main
#if defined(FILES_CASE)
#define fstatvfs fixture_statvfs
#include "../../../apps/files/files.c"
#undef fstatvfs
int fixture_statvfs(int fd, struct statvfs *info) {
    (void)fd;
    memset(info, 0, sizeof *info);
    info->f_bavail = 1024; info->f_frsize = 1024;
    return 0;
}
static struct entry original[] = {
    {"Examples",0,1700000000,true,false},
    {"Original landscape.txt",128,1700000000,false,false},
    {"Original short note.txt",512,1700000000,false,false}
};
static void prepare(void) {
    entries=original;entry_count=3;
    list=(struct kit_list){.count=3,.label=row_label,.value=row_value};
}
static void render_step(unsigned i) {
    list.selected=(int)(i%3);
    snprintf(here,sizeof here,"%s",i%2?"Examples/Notes":"");
    draw();
}
#elif defined(PHOTOS_CASE)
#include "../../../apps/photos/photos.c"
static struct entry original[12];
static struct album example={"Example","ORIGINAL EXAMPLES",12};
static struct picture *swatch(uint32_t color) {
    struct picture *p=calloc(1,ROOM(80,60));
    assert(p);
    p->state=DONE;p->w=p->full_w=80;p->h=p->full_h=60;
    for (int i=0;i<80*60;i++)p->pixel[i]=color;
    return p;
}
static void prepare(void) {
    album=&example;album_count=1;entry=original;count=12;
    for(int i=0;i<count;i++){
        original[i]=(struct entry){"ORIGINAL SWATCH",i,NOTHING,0};
        thumb[i]=(struct place){.picture=swatch(0x223344U+(unsigned)i*0x080400U),
                               .entry=i,.box_w=CELL_W,.box_h=CELL_H};
    }
}
static void render_step(unsigned i) {
    chosen=i%12;
    level=0;
    if(i%2)draw_grid();else draw_picture();
}
static void cleanup(void) { for(int i=0;i<count;i++)free(thumb[i].picture); }
#elif defined(NOTES_CASE)
#include "../../../apps/notes/notes.c"
static void prepare(void) {
    strcpy(notes.text[0],"An original short note.");
    for(int n=0;n<10;n++)strcat(notes.text[1],"abcdefghijklmnopqrstuvw ");
    for(int n=0;n<20;n++)strcat(notes.text[2],"abcdefghijklmnopqrstuvw ");
}
static void render_step(unsigned i) { assert(!read_note(i%3)); }
#elif defined(TERMINAL_CASE)
/* The source's actual reviewable help function is extracted without
 * linking or starting the terminal's PTY/shell. */
#include "bird-kit.h"
#include <string.h>
static bool typing, control;
static int back;
#define KEY_ROW 28
#define KEYS_Y (KIT_H - 5 * (KEY_ROW + 6))
#define HELP_H 24
#include "terminal-help-fixture.h"
static void prepare(void) {}
static void render_step(unsigned i) {
    typing=i%3!=1;
    back=i%3==2?2000:0;
    control=i%5==0;
    kit_fill(0,0,KIT_W,KIT_H,KIT_BACK);
    draw_help();
}
#else
#error choose an app
#endif
#undef main
static struct kit_event back_event(int limit,void *data) {
    (void)limit;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
int main(void)
{
    kit_open_inside(back_event,NULL);
    prepare();
    for(unsigned i=0;i<1000;i++)render_step(i);
    struct sample base=sample();
    printf("warm fd=%u heap=%zu rss_kb=%lu\n",base.fds,base.heap,base.rss_kb);
    for(unsigned batch=0;batch<10;batch++){
        for(unsigned i=0;i<1000;i++)render_step(i);
        struct sample now=sample();
        printf("%u fd=%u heap=%zu rss_kb=%lu\n",1000*(batch+1),now.fds,now.heap,now.rss_kb);
        assert(now.fds==base.fds && now.heap<=base.heap+16384);
    }
#ifdef PHOTOS_CASE
    cleanup();
#endif
    return 0;
}
