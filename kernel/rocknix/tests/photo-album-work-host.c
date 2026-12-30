/* Q6b: compare actual album discovery work by ordinary filename only. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
static unsigned paths, allocs, unknown;
static int path_printf(char *out,size_t space,const char *format,...)
{
    if(!strcmp(format,"%s/%s"))paths++;
    va_list args;va_start(args,format);
    int n=vsnprintf(out,space,format,args);
    va_end(args);return n;
}
static void *album_resize(void *at,size_t bytes){allocs++;return realloc(at,bytes);}
static struct dirent *observed_readdir(DIR *dir){
    struct dirent *e=readdir(dir);
    if(e && e->d_name[0]!='.' && e->d_type==DT_UNKNOWN)unknown++;
    return e;
}
#define snprintf path_printf
#define realloc album_resize
#define readdir observed_readdir
#define main app_main
#include "../../../apps/photos/photos.c"
#undef main
#undef readdir
#undef realloc
#undef snprintf

int main(int argc,char **argv){
    assert(argc==4);
    int expected=atoi(argv[2]), pictures=atoi(argv[3]);
    assert(!find_albums(argv[1],"Original",3));
    assert(album_count==expected);
    qsort(albums,(size_t)album_count,sizeof *albums,by_title);
    for(int i=0;i<album_count;i++){
        assert(albums[i].count==pictures);
        char title[64];
        if(expected==1)strcpy(title,"Original");
        else snprintf(title,sizeof title,"Album %04d",i);
        assert(!strcmp(albums[i].title,title));
        free(albums[i].folder);free(albums[i].title);
    }
    free(albums);
    printf("%d albums/%d pictures each: %u path formats, %u reallocs, %u unknown entries\n",
           expected,pictures,paths,allocs,unknown);
#ifndef REPORT_ONLY
    unsigned dirs=expected==1?0U:(unsigned)expected;
    assert(paths<=dirs+unknown);
    assert(allocs<=(expected==1?1U:11U));
#endif
    return 0;
}
