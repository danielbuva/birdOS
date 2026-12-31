/* Ordinary Files preparation from a disposable fictional directory.
 * No Files startup, jobs, writes, copying, actual card or device. */
#define _GNU_SOURCE
#define main files_program_main
#define fstatvfs fixture_statvfs
#include "../../../apps/files/files.c"
#undef main
#undef fstatvfs
#include <assert.h>
#include "first-picture-fixture.h"

extern int fstatvfs(int fd,struct statvfs *info);
static bool reference;
int fixture_statvfs(int fd,struct statvfs *info)
{
    /* Count the actual volume query, but make displayed free space repeatable. */
    if (!reference && fstatvfs(fd,info)) return -1;
    memset(info,0,sizeof(*info));
    info->f_bavail=1024;info->f_frsize=4096;
    return 0;
}
static struct kit_event wait_one(int limit,void *data)
{ (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0}; }

static struct entry expected[]={
    {.name="Alpha folder",.folder=true},
    {.name="Beta folder",.folder=true},
    {.name="Original item 00.txt",.size=1000,.time=1700000000},
    {.name="Original item 01.txt",.size=1001,.time=1700003600},
    {.name="Original long document name for ordinary status display.txt",.size=1002,.time=1700007200},
    {.name="Zeta.txt",.size=1003,.time=1700010800},
};
int main(int argc,char **argv)
{
    assert(argc==3);
    assert(!setenv("TZ","UTC",1));tzset();
    first_picture_begin(argv[2]);
    kit_open_inside(wait_one,NULL);
    root=open(argv[1],O_RDONLY|O_DIRECTORY|O_CLOEXEC);assert(root>=0);
    strcpy(here,"Downloads");
    list=(struct kit_list){.label=row_label,.value=row_value};
    read_folder(expected[2].name);
    draw();
    measure_end();
    assert(entry_count==6 && list.count==6 && list.selected==2);
    for(int i=0;i<6;i++) {
        assert(!strcmp(entries[i].name,expected[i].name));
        assert(entries[i].folder==expected[i].folder && !entries[i].marked);
        if(!entries[i].folder) assert(entries[i].size==expected[i].size && entries[i].time==expected[i].time);
    }
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    static uint32_t previous[KIT_W*KIT_H];
    memcpy(previous,kit_canvas(),sizeof(previous));
    clear_entries();
    entries=expected;entry_count=6;
    list=(struct kit_list){.count=6,.selected=2,.label=row_label,.value=row_value};
    reference=true;draw();
    assert(!memcmp(previous,kit_canvas(),sizeof(previous)));
#else
    clear_entries();
#endif
    close(root);
    return 0;
}
