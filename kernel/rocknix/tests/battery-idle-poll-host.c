/* Record only the four ordinary synthetic Battery inputs; forward all opens. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <unistd.h>

int __real_open(const char *, int, ...);
int __wrap_open(const char *path, int flags, ...)
{
    int fd;
    if ((flags & O_CREAT) || ((flags & O_TMPFILE) == O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode_t mode = va_arg(ap, mode_t);
        va_end(ap);
        fd = __real_open(path, flags, mode);
    } else {
        fd = __real_open(path, flags);
    }
    int saved = errno;
    const char *root = getenv("BIRD_BATTERY_SYS");
    static const char *const names[] = {"capacity","status","battery-log","play-log"};
    if (root)
        for (size_t i=0; i<sizeof(names)/sizeof(*names); i++) {
            char wanted[512];
            int len=snprintf(wanted,sizeof(wanted),"%s/%s",root,names[i]);
            if (len>0 && (size_t)len<sizeof(wanted) && !strcmp(path,wanted)) {
                const char *log=getenv("BIRD_BATTERY_QUERY_LOG");
                assert(log);
                int out=__real_open(log,O_WRONLY|O_CREAT|O_APPEND|O_CLOEXEC,0600);
                assert(out>=0);
                char line[32];
                int n=snprintf(line,sizeof(line),"%s\n",names[i]);
                assert(write(out,line,n)==n && !close(out));
                break;
            }
        }
    errno=saved;
    return fd;
}
