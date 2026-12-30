/* Q6d: actual title matching on original disposable directory names. */
#define _GNU_SOURCE
#include <assert.h>
#include <dirent.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static unsigned formats, unknown;
static int path_printf(char *out,size_t space,const char *format,...){
    if(!strcmp(format,"%s/%s"))formats++;
    va_list args;va_start(args,format);
    int n=vsnprintf(out,space,format,args);
    va_end(args);return n;
}
static struct dirent *observed_readdir(DIR *dir){
    struct dirent *e=readdir(dir);
    if(e && e->d_name[0]!='.' && e->d_type==DT_UNKNOWN)unknown++;
    return e;
}
#define snprintf path_printf
#define readdir observed_readdir
#define main guide_main
#include "../../../apps/guide/guide.c"
#undef main
#undef readdir
#undef snprintf
static void whole_local_lookup(const char *game,const char *media_root)
{
    assert(!setenv("BIRD_MEDIA",media_root,1));
    struct game g;
    assert(game_of(&g,game));
    char paths[GUIDES][PATH];
    struct found f={.path=paths};
    guides_of(&f,&g);
    assert(f.count==3 && guide_has(game));
    char expected[PATH];
    snprintf(expected,sizeof expected,"%s/%s.txt",g.folder,g.stem);
    assert(!strcmp(paths[0],expected));
    snprintf(expected,sizeof expected,"%s/READ/Guides/GB/Original Quest.txt",media_root);
    assert(!strcmp(paths[1],expected));
    snprintf(expected,sizeof expected,"%s/READ/Guides/Original Quest.md",media_root);
    assert(!strcmp(paths[2],expected));
}
int main(int argc,char **argv){
    if(argc==4){
        assert(!strcmp(argv[1],"local"));
        whole_local_lookup(argv[2],argv[3]);
        puts("local lookup: first beside, two sorted shelf guides, existence true");
        return 0;
    }
    assert(argc==2 || argc==3);
    int expected_matches=argc==3?1:3;
    struct game g;
    assert(game_of(&g,"/storage/roms/GB/Original Quest.gb"));
    char paths[GUIDES][PATH];
    struct found f={.count=0,.limit=GUIDES,.drawer=-1,.path=paths};
    formats=unknown=0;
    search_folder(&f,argv[1],&g);
    assert(f.count==expected_matches);
    qsort(f.path,f.count,PATH,by_path);
    static const char *const suffix[]={"/Original Quest", "/Original Quest.md", "/Original Quest.txt"};
    for(int i=0;i<f.count;i++){
        char expected[PATH];
        snprintf(expected,sizeof expected,"%s%s",argv[1],suffix[i]);
        assert(!strcmp(paths[i],expected));
    }
    printf("list: %u candidate path formats, %u unknown entries, %d exact matches\n",formats,unknown,f.count);
#ifndef REPORT_ONLY
    assert(formats<=(unsigned)expected_matches+unknown);
#endif
    f=(struct found){.count=0,.limit=1,.drawer=-1};
    formats=unknown=0;
    search_folder(&f,argv[1],&g);
    assert(f.count==1);
    printf("exists: %u candidate path formats, %u unknown entries\n",formats,unknown);
#ifndef REPORT_ONLY
    assert(formats<=unknown);
#endif
    return 0;
}
