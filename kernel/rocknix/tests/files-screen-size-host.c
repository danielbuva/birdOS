/* Ordinary file-browser pictures with generated display-only entries. */
#define main files_main
#define fstatvfs fixture_statvfs
#include "../../../apps/files/files.c"
#undef main
#undef fstatvfs
#include "screen-text-audit.h"
int fixture_statvfs(int fd, struct statvfs *info) {
    (void)fd;
    memset(info, 0, sizeof(*info));
    info->f_bavail = 1024;
    info->f_frsize = 1024;
    return 0;
}
static struct kit_event wait_one(int limit, void *data) {
    (void)limit; (void)data;
    return (struct kit_event){KIT_PRESS, KIT_B};
}
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    FILE *out = fopen(argv[1], "wb");
    if (!out) return 2;
    kit_open_inside(wait_one, NULL);
    struct entry original[] = {
        {"Examples",0,1700000000,true,false},
        {"Original landscape.txt",128,1700000000,false,false},
        {"Original short note.txt",512,1700000000,false,false}
    };
    entries = original; entry_count = 3;
    list = (struct kit_list){.count=3,.selected=0,.label=row_label,.value=row_value};
    const char *const paths[] = {"", "Examples", "Examples/Notes/Original folder"};
    for (unsigned i=0;i<3;i++) {
        snprintf(here,sizeof(here),"%s",paths[i]);
        list.selected=(int)i;
        screen_text_frame("files");
        draw();
        screen_text_report("files",(int)i);
        if (fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)!=(size_t)KIT_W*KIT_H) return 3;
    }
    /* Additional long, valid original names: audit only, no new golden frames. */
    static char long_name[201];
    memset(long_name,'A',196);
    strcpy(long_name+196,".txt");
    original[1].name=long_name;
    list.selected=1;
    snprintf(here,sizeof(here),"%s","Examples/Original collection/An original folder with a long descriptive name for display");
    screen_text_frame("files long name");
    draw();
    screen_text_report("files",3);
    return fclose(out)!=0;
}
