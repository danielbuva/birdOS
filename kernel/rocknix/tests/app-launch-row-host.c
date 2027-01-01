/* Actual launch-only row predicate, with the original shared parser.
 * Observe ordinary line visits; never enter a scope, mount, store or app.
 */
#define _GNU_SOURCE
#include <assert.h>
#include "../../../tools/system/bird-app.h"

static size_t visits, bytes, matches;
static int observed_line(const char **at, const char *key, char *line, size_t size, char *f[APP_FIELDS])
{
    const char *before = *at;
    int n = app_line(at, key, line, size, f);
    for (const char *p = before; p < *at; p++)
        if (*p == '\n')
            visits++;
    bytes += (size_t)(*at - before); /* all ordinary fixture lines fit; newline becomes NUL */
    matches += n != 0;
    return n;
}
#define BIRD_NO_SYSTEMD
#define main scope_program_main
#define app_line observed_line
#include "../../../tools/system/bird-scope.c"
#undef app_line
#undef main

int main(int argc, char **argv)
{
    assert(argc == 3);
    FILE *file = fopen(argv[1],"r");
    char buf[APP_TEXT + 1], line[1200], *f[APP_FIELDS];
    assert(file);
    size_t n = fread(buf,1,sizeof(buf)-1,file);
    assert(!ferror(file) && feof(file) && !fclose(file));
    buf[n]=0;
    const char *at=buf;
    int fields;
    bool old=false;
    while ((fields=observed_line(&at,"row",line,sizeof(line),f)))
        old |= !strcmp(fields==4 ? f[3] : "",argv[2]);
    assert(old);
    size_t old_visits=visits, old_bytes=bytes, old_matches=matches;
    visits=bytes=matches=0;
    assert(package_row(buf,argv[2],line,sizeof(line),f));
    assert(visits<=old_visits && bytes<=old_bytes && matches<=old_matches);
    printf("%zu %zu %zu %zu %zu %zu\n",old_visits,visits,old_bytes,bytes,old_matches,matches);
    return 0;
}
