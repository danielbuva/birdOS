/* Ordinary Files root on a disposable tree. The one directory creation
 * attempt at entry is intercepted; only navigation and exit are exercised. */
#define main files_program_main
#define mkdirat no_mkdirat
#include "../../../apps/files/files.c"
#undef main
#undef mkdirat
#include <assert.h>

static unsigned mkdirs;
int no_mkdirat(int fd,const char *path,mode_t mode)
{
    struct stat info;
    assert(!strcmp(path,"Downloads") && mode==0755 && fd==root);
    assert(!fstatat(fd,path,&info,AT_SYMLINK_NOFOLLOW) && S_ISDIR(info.st_mode));
    mkdirs++;
    errno=EEXIST;
    return -1;
}

int main(void)
{
    assert(!screen("") && mkdirs==1);
    return 0;
}
