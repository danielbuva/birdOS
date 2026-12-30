/* Q6c: actual read_folder of ordinary original names in disposable root. */
#define _GNU_SOURCE
#include <assert.h>
#include <string.h>
#include <stdio.h>
static const char *wanted;
static unsigned compares;
static int compare_name(const char *a,const char *b){
    if(b==wanted)compares++;
    return strcmp(a,b);
}
#define strcmp compare_name
#define main files_main
#include "../../../apps/files/files.c"
#undef main
#undef strcmp

int main(int argc,char **argv){
    assert(argc==2);
    root=open(argv[1],O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    assert(root>=0);
    strcpy(here,"Downloads");
    static const char *const names[]={"Example00000.txt","Example10000.txt","Example19999.txt","example10000.txt"};
    static const int selected[]={0,10000,20000,10001};
    for(unsigned i=0;i<sizeof names/sizeof *names;i++){
        wanted=names[i];compares=0;
        read_folder(wanted);
        assert(entry_count==20001 && list.count==20001);
        assert(list.selected==selected[i] && !strcmp(entries[list.selected].name,wanted));
        printf("%s row %d: %u exact selection comparisons\n",wanted,list.selected,compares);
#ifndef REPORT_ONLY
        assert(compares==(unsigned)selected[i]+1);
#endif
    }
    clear_entries();close(root);
    return 0;
}
