/* K2: ordinary invented file names in memory, no filesystem operations. */
#define main files_main
#define fstatvfs fixture_statvfs
#include "../../../apps/files/files.c"
#undef fstatvfs
#undef main
#include <assert.h>
int fixture_statvfs(int fd,struct statvfs *v){
    (void)fd;memset(v,0,sizeof(*v));v->f_bavail=1024;v->f_frsize=1024;return 0;
}
static struct kit_event done(int ms,void *data){
    (void)ms;(void)data;return (struct kit_event){KIT_PRESS,KIT_B};
}
int main(int argc,char **argv){
    assert(argc==2);
    kit_open_inside(done,NULL);
    static struct entry original[24];
    static char names[24][48];
    for(int i=0;i<24;i++){
        snprintf(names[i],sizeof(names[i]),"Original note %02d.txt",i+1);
        original[i]=(struct entry){names[i],128,1700000000,false,false};
    }
    entries=original;entry_count=24;
    list=(struct kit_list){.count=24,.selected=2,.label=row_label,.value=row_value};
    strcpy(here,"Examples");
    draw();
    FILE *out=fopen(argv[1],"wb");assert(out);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
    assert(!fclose(out));
    printf("rows=%d top=%d selected=%d\n",list.rows,list.top,list.selected);
    assert(list.top==0&&list.selected==2);
}
