/* Separate full-system guest observer, never part of a production build.
 * Sample at the first-picture checkpoint, before raw frame serialization. */
#ifdef BIRD_GUEST_PEAK_RSS
#include <assert.h>
#include <stdio.h>
#include <sys/resource.h>
static void guest_peak_rss(void)
{
    struct rusage usage;
    assert(!getrusage(RUSAGE_SELF,&usage) && usage.ru_maxrss>0);
    printf("peak_kib=%ld\n",usage.ru_maxrss);
}
#else
#define guest_peak_rss() ((void)0)
#endif
