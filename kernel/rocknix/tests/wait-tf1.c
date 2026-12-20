/* Drive the actual TF1 wait loop with a millisecond clock. Linux ppoll
 * writes the remaining time back even on an unrelated directory event. */
#include <assert.h>
#include <string.h>

#define BIRD_HOST
#include "../stock-root/bird-wait-tf1.c"

static int now, disk, partition, noise, checked_disk;

static long call(long number, long a, long b, long c)
{
    switch (number) {
    case SYS_inotify_init1:
        return 3;
    case SYS_inotify_add_watch:
        assert(a == 3 && !strcmp((char *)b, "/dev"));
        return 1;
    case SYS_faccessat:
        if (!strcmp((char *)b, "/dev/mmcblk0p1"))
            return now >= partition ? 0 : -1;
        assert(!strcmp((char *)b, "/dev/mmcblk0"));
        checked_disk++;
        return now >= disk ? 0 : -1;
    case SYS_ppoll: {
        long left[2];
        memcpy(left, (void *)c, sizeof(left));
        assert(!left[0] && left[1] > 0 && now < 82);
        int limit = now + left[1] / 1000000;
        int event = noise ? now + 1 : limit + 1;
        if (disk > now && disk < event)
            event = disk;
        if (partition > now && partition < event)
            event = partition;
        now = event <= limit ? event : limit;
        left[1] = (limit - now) * 1000000L;
        memcpy((void *)c, left, sizeof(left));
        return event <= limit;
    }
    case SYS_read:
        assert(a == 3);
        return 16;
    default:
        assert(0);
    }
    return -1;
}

static void check(int parent_ms, int part_ms, int finish, int success)
{
    disk = parent_ms;
    partition = part_ms;
    for (noise = 0; noise < 2; noise++) {
        now = checked_disk = 0;
        assert(wait_tf1() == !success);
        assert(now == finish);
        assert(checked_disk == (finish >= 50 && part_ms != 50));
    }
}

int main(void)
{
    check(0, 0, 0, 1);
    check(30, 38, 38, 1);
    check(30, 50, 50, 1);
    check(32, 64, 64, 1);
    check(36, 70, 70, 1);
    check(90, 120, 50, 0);
    check(36, 110, 82, 0);
    return 0;
}
