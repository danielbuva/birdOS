/* Drive the actual TF1 wait loop with a millisecond clock. Linux ppoll
 * writes the remaining time back even on an unrelated directory event. */
#include <assert.h>
#include <string.h>

#define BIRD_HOST
#include "../stock-root/bird-wait-tf1.c"

static int now, disk, partition, mark, noise, from, longest, watched;

static int race, closed, opens, six;

static long call(long number, long a, long b, long c)
{
    switch (number) {
    case SYS_openat:
        assert(a == AT_FDCWD && c == 0);
        if (!strcmp((char *)b, "bird")) {
            if (now < partition) return -1;
            assert(!opens);
            opens++;
            return 4;
        }
        assert(opens == 1);
        if (!strcmp((char *)b, "p6")) return six && now >= mark ? 6 : -1;
        assert(!strcmp((char *)b, "p2"));
        return now >= mark ? 5 : -1;
    case SYS_close:
        assert(a == 3);
        closed++;
        return 0;
    case SYS_inotify_init1:
        return 3;
    case SYS_inotify_add_watch:
        assert(a == 3 && !strcmp((char *)b, watched++ ? "/run/bird" : "/dev"));
        from = now;
        if (race) partition = mark = now; /* no event for earlier names */
        return 1;
    case SYS_faccessat:
        if (!strcmp((char *)b, "/run/bird/ahead")) {
            longest = 10;
            return now >= mark ? 0 : -1;
        }
        assert(!strcmp((char *)b, "/dev/mmcblk0p1"));
        longest = 500;
        return now >= partition ? 0 : -1;
    case SYS_ppoll: {
        long left[2];
        memcpy(left, (void *)c, sizeof(left));
        assert(!left[0] && left[1] > 0 && now < from + longest);
        int limit = now + left[1] / 1000000;
        int event = noise ? now + 1 : limit + 1;
        if (disk > now && disk < event)
            event = disk;
        if (partition > now && partition < event)
            event = partition;
        if (mark > now && mark < event)
            event = mark;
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

static void with(const char *file, int parent_ms, int part_ms, int mark_ms, int finish, int success)
{
    disk = parent_ms;
    partition = part_ms;
    mark = mark_ms;
    for (noise = 0; noise < 2; noise++) {
        now = watched = 0;
        assert(wait_tf1(file) == !success);
        assert(now == finish);
    }
}

static void check(int parent_ms, int part_ms, int finish, int success)
{
    with(0, parent_ms, part_ms, 0, finish, success);
}

/* With and without unrelated directory events. A failed open before a
 * notification does not cost another 500 ms for the second partition. */
static void reader(int first, int second, int during_watch, int finish, int success)
{
    char *paths[] = {"bird", "p6", "p2"};
    for (noise = 0; noise < 2; noise++) for (six = 0; six < 2; six++) {
        long bird = -1, data = -1;
        now = watched = closed = opens = disk = 0;
        race = during_watch;
        partition = first;
        mark = second;
        longest = 500;
        assert(open_partitions(3, paths, &bird, &data) == !success);
        assert(now == finish && watched == !!(first || second));
        if (success) {
            assert(bird == 4 && data == (six ? 6 : 5));
            assert(closed == watched);
        }
        race = 0;
    }
}

int main(void)
{
    reader(0, 0, 0, 0, 1);
    reader(40, 50, 1, 0, 1);
    reader(0, 50, 1, 0, 1);
    reader(0, 20, 0, 20, 1);
    reader(20, 10, 0, 20, 1);
    reader(120, 123, 0, 123, 1);
    reader(499, 500, 0, 500, 1);
    reader(499, 501, 0, 500, 0);
    reader(9999, 10, 0, 500, 0);
    check(0, 0, 0, 1);
    check(30, 38, 38, 1);
    check(30, 50, 50, 1);
    check(32, 64, 64, 1);
    check(36, 70, 70, 1);
    check(90, 120, 120, 1);     /* a split kernel, whose card driver waits for its code */
    check(498, 500, 500, 1);
    check(499, 501, 500, 0);
    check(36, 9999, 500, 0);
    /* The reader ahead has the card a moment later, long before, or never. */
    with("/run/bird/ahead", 30, 38, 39, 39, 1);
    with("/run/bird/ahead", 0, 1, 11, 11, 1);
    with("/run/bird/ahead", 30, 38, 20, 38, 1);
    with("/run/bird/ahead", 498, 500, 505, 505, 1);
    with("/run/bird/ahead", 30, 38, 9999, 48, 0);
    with("/run/bird/ahead", 30, 9999, 9999, 500, 0);
    return 0;
}
