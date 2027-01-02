#define _GNU_SOURCE
#include <string.h>
#include <assert.h>
size_t counted_strlen(const char *);
#define main files_program_main
#define strlen counted_strlen
#define kit_text_width counted_width
#define fstatvfs fixture_statvfs
#include BIRD_FILES_SOURCE
#undef main
#undef strlen
#undef kit_text_width
#undef fstatvfs
static unsigned path_scans, width_calls;
size_t counted_strlen(const char *s) {
    if (s == here) ++path_scans;
    return strlen(s);
}
int kit_text_width(const char *,int);
int counted_width(const char *s, int scale) {
    ++width_calls;
    return kit_text_width(s,scale);
}
int fixture_statvfs(int fd, struct statvfs *info) {
    (void)fd; memset(info,0,sizeof(*info)); info->f_bavail=1024;info->f_frsize=4096;return 0;
}
static struct kit_event wait_one(int limit,void *data) {
    (void)limit; (void)data; return (struct kit_event){KIT_QUIT,0};
}
int main(int argc,char **argv) {
    assert(argc==3);
    kit_open_inside(wait_one,NULL);
    root=open(argv[1],O_RDONLY|O_DIRECTORY|O_CLOEXEC);assert(root>=0);
    FILE *output=fopen(argv[2],"wb");assert(output);
    const char *paths[]={"","Downloads","Downloads/Original documents and articles","Downloads/Original documents and articles/Original read-only folder","Downloads/Original documents and articles/Original read-only folder/Original collection","Downloads/Original documents and articles","Downloads"};
    const char *selects[]={"Downloads","Original documents and articles","Original item 1024.txt","Original collection","Original note.txt","Original read-only folder","Original documents and articles"};
    for (unsigned i=0;i<sizeof(paths)/sizeof(*paths);i++) {
        strcpy(here,paths[i]); list=(struct kit_list){.label=row_label,.value=row_value};
        path_scans=width_calls=0;
        read_folder(selects[i]);
        unsigned scan=path_scans;
        draw();
        assert(entry_count && !strcmp(entries[list.selected].name,selects[i]));
        printf("%u rows=%d here_scans=%u widths=%u selected=%d\n",i,entry_count,scan,width_calls,list.selected);
        assert(fwrite(kit_canvas(),4,KIT_W*KIT_H,output)==(size_t)KIT_W*KIT_H);
        for(int j=0;j<entry_count;j++) {
            assert(fprintf(output,"%s\t%llu\t%lld\t%d\t%d\n",entries[j].name,(unsigned long long)entries[j].size,(long long)entries[j].time,entries[j].folder,entries[j].marked)>0);
        }
    }
    clear_entries(); fclose(output); close(root);
    return 0;
}
