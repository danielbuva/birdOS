/* Separate full-system guest observer, never part of a production build.
 * Sample at the first-picture checkpoint, before raw frame serialization. */
#ifdef BIRD_GUEST_PEAK_RSS
#include <assert.h>
#include <stdio.h>
#include <sys/resource.h>
#ifdef BIRD_GUEST_CAPACITY
#include <string.h>
/* Observed build only: these extra reads are not part of the V4 RSS gate. */
static void capacity_values(const char *path, const char *scope,
                            const char *const *keys, size_t count)
{
    FILE *f = fopen(path, "r");
    assert(f);
    char line[256], key[64];
    unsigned long value;
    size_t found = 0;
    while (fgets(line, sizeof(line), f)) {
        if (sscanf(line, "%63[^:]: %lu kB", key, &value) != 2)
            continue;
        for (size_t i = 0; i < count; i++)
            if (!strcmp(key, keys[i])) {
                printf("capacity %s %s %lu\n", scope, key, value);
                found++;
            }
    }
    assert(found == count && !fclose(f));
}
#endif
static void guest_peak_rss(void)
{
    struct rusage usage;
    assert(!getrusage(RUSAGE_SELF,&usage) && usage.ru_maxrss>0);
    printf("peak_kib=%ld\n",usage.ru_maxrss);
#ifdef BIRD_GUEST_CAPACITY
    static const char *const self[] = {"Rss", "Pss", "Pss_Anon", "Pss_File", "Pss_Shmem",
                                       "Private_Clean", "Private_Dirty", "Swap"};
    static const char *const system[] = {"MemTotal", "MemAvailable", "Cached", "Shmem",
                                         "SReclaimable", "Slab"};
    capacity_values("/proc/self/smaps_rollup", "process", self, sizeof(self)/sizeof(*self));
    capacity_values("/proc/meminfo", "system", system, sizeof(system)/sizeof(*system));
#endif
}
#else
#define guest_peak_rss() ((void)0)
#endif
