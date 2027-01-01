/* Free Games home only: exit housekeeping is intercepted, no file unlinked. */
#define main games_program_main
#define unlink no_unlink
#include "../../../apps/games/games.c"
#undef main
#undef unlink
#include <assert.h>

static unsigned cleanup;
int no_unlink(const char *path)
{
    char expected[600];
    assert(roms && snprintf(expected,sizeof expected,"%s/.games-download",roms)<(int)sizeof expected);
    assert(!strcmp(path,expected));
    cleanup++;
    errno=ENOENT;
    return -1;
}

int main(void)
{
    assert(!games_program_main());
    assert(cleanup==1 && wifi_in==-1 && !wifi);
    return 0;
}
