/* Shared positive host resource sampler. The descriptor count includes
 * the sampler's own directory handle; RSS is descriptive, not a gate. */
#ifndef BIRD_HOST_RESOURCE_SAMPLE_H
#define BIRD_HOST_RESOURCE_SAMPLE_H
#include <assert.h>
#include <dirent.h>
#include <malloc.h>
#include <stdio.h>
#include <unistd.h>
struct sample { unsigned fds; size_t heap; unsigned long rss_kb; };
static struct sample sample(void)
{
    unsigned fds = 0;
    DIR *dir = opendir("/proc/self/fd");
    assert(dir);
    struct dirent *entry;
    while ((entry = readdir(dir)))
        if (entry->d_name[0] != '.') fds++;
    closedir(dir);
    FILE *f = fopen("/proc/self/statm", "r");
    unsigned long pages, resident;
    assert(f && fscanf(f, "%lu %lu", &pages, &resident) == 2);
    fclose(f);
    return (struct sample){fds, mallinfo2().uordblks,
                           resident * (unsigned long)sysconf(_SC_PAGESIZE) / 1024};
}
#endif
