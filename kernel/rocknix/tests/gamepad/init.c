/* PID 1 of the gamepad guest. Times are the guest's own clock, so they show
 * what the driver waits for, never what a handheld would measure. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define N 200
#define BENCH "/sys/bus/platform/devices/bench/"
#define POLL "/sys/class/input/event0/device/poll"
static int pad, line_fd;

static void fail(const char *why)
{
	printf("FAIL %s (errno %d)\n", why, errno);
	sync();
	reboot(RB_POWER_OFF);
	for (;;) pause();
}
#define need(ok) do { if (!(ok)) fail(#ok); } while (0)

static double now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static void wait_ms(double ms)
{
	struct timespec t = { 0, (long)(ms * 1e6) };
	nanosleep(&t, NULL);
}

static double drive(int line, int level)
{
	char text[16];
	int n = sprintf(text, "%d %d\n", line, level);
	double at = now();
	need(pwrite(line_fd, text, n, 0) == n);
	return at;
}

static void put(const char *path, int value)
{
	char text[16];
	int fd = open(path, O_WRONLY), n = sprintf(text, "%d\n", value);
	need(fd >= 0 && write(fd, text, n) == n);
	close(fd);
}

static double event(int type, int *value, int timeout);
static int redone;
/* An emulated CPU can stall for longer than the driver's own window. Such a
 * round says nothing about the driver. Repeat it, within reason. */
static void redo(void)
{
	int value;
	need(++redone < N);
	wait_ms(40);
	while (event(EV_KEY, &value, 0)) {}
	while (event(EV_ABS, &value, 0)) {}
}

/* The next event of one type, as the kernel stamped it. 0 on timeout. */
static double event(int type, int *value, int timeout)
{
	struct pollfd p = { pad, POLLIN, 0 };
	struct input_event e;
	while (poll(&p, 1, timeout) == 1) {
		need(read(pad, &e, sizeof(e)) == sizeof(e));
		if (e.type == type) {
			*value = e.value;
			return e.input_event_sec * 1e3 + e.input_event_usec / 1e3;
		}
	}
	return 0;
}

static int order(const void *a, const void *b)
{
	double x = *(const double *)a, y = *(const double *)b;
	return (x > y) - (x < y);
}

static void show(const char *name, double *ms)
{
	qsort(ms, N, sizeof(*ms), order);
	printf("%-22s median %6.2f  p95 %6.2f  max %6.2f ms (n=%d)\n",
	       name, ms[N / 2], ms[N * 95 / 100], ms[N - 1], N);
}

static int conversions(void)
{
	char text[16] = "";
	int fd = open(BENCH "sample", O_RDONLY);
	need(fd >= 0 && read(fd, text, sizeof(text) - 1) > 0);
	close(fd);
	return atoi(text);
}

/* Returns the real time between scans of the four axes. */
static double stick(int interval)
{
	double ms[N];
	char name[32];
	int value;
	put(POLL, interval);
	int first = conversions();
	double start = now();
	wait_ms(900);
	double period = (now() - start) * 4 / (conversions() - first);
	for (int i = 0; i < N; i++) {
		wait_ms(25 + rand() % 1000 / 100.0);
		while (event(EV_ABS, &value, 0)) {}
		double at = now();
		put(BENCH "sample", i & 1 ? 2000 : 2600);
		double stamp = event(EV_ABS, &value, 200);
		need(stamp);
		ms[i] = stamp - at;
		if (ms[i] <= 0) {	/* the tail of the previous movement */
			redo();
			put(BENCH "sample", i & 1 ? 2600 : 2000);
			i--;
		}
	}
	sprintf(name, "stick, poll=%d", interval);
	show(name, ms);
	printf("%-22s every %.2f ms\n", "  scans", period);
	put(BENCH "sample", 2000);
	return period;
}

static void want(int fd, unsigned long types)
{
	struct input_mask mask = { EV_SYN, sizeof(types), (unsigned long)&types };
	need(!ioctl(fd, EVIOCSMASK, &mask));
}

static int scans(int ms)
{
	int first = conversions();
	wait_ms(ms);
	return conversions() - first;
}

static int reader(const char *path)
{
	int fd = open(path, O_RDONLY | O_NONBLOCK);
	need(fd >= 0);
	return fd;
}

/* The sticks are read only while somebody listens to them. The menu and the
 * controls daemon ask for buttons, everything else keeps the default. */
static void check_demand(int chosen)
{
	const unsigned long keys = 1UL << EV_SYN | 1UL << EV_KEY;
	const char *event0 = "/dev/input/event0";
	struct input_absinfo axis;
	int value, first, game, daemon;

	need(scans(100));
	want(pad, keys);
	need(!scans(200));
	daemon = reader(event0);
	want(daemon, keys);
	need(!scans(200));
	drive(3, 1);
	need(event(EV_KEY, &value, 100) && value == 1);
	drive(3, 0);
	need(event(EV_KEY, &value, 100) && value == 0);

	/* A game sees where the stick is now, not where the menu left it. */
	put(BENCH "sample", 2600);
	first = conversions();
	game = reader(event0);
	need(conversions() >= first + 4);
	need(!ioctl(game, EVIOCGABS(ABS_X), &axis) && axis.value);
	need(scans(100));
	put(POLL, 0);
	need(!scans(100));
	put(POLL, chosen);
	need(scans(100));
	/* Listening to no axis is the same as not listening to axes. */
	unsigned long none = 0;
	struct input_mask axes = { EV_ABS, sizeof(none), (unsigned long)&none };
	need(!ioctl(game, EVIOCSMASK, &axes) && !scans(100));
	none = 1UL << ABS_X;
	need(!ioctl(game, EVIOCSMASK, &axes) && scans(100));
	close(game);
	need(!scans(200));
	put(BENCH "sample", 2000);

	/* A joydev reader has no mask, so it counts. Writes to poll do not. */
	game = reader("/dev/input/js0");
	need(scans(100));
	close(game);
	need(!scans(100));
	put(POLL, 0);
	put(POLL, chosen);
	need(!scans(100));
	put("/sys/class/input/event0/device/inhibited", 1);
	put("/sys/class/input/event0/device/inhibited", 0);
	need(!scans(100));

	/* Killed games never clean up. Race opens, masks, poll and exits. */
	for (int i = 0; i < 4; i++) {
		if (fork()) continue;
		for (int n = 0; n < 60; n++) {
			int fd = reader(i & 1 ? event0 : "/dev/input/js0");
			if (i & 1) want(fd, n & 1 ? keys : ~0UL);
			if (i == 3) put(POLL, n % 3 ? chosen : 0);
			wait_ms(rand() % 40 / 10.0);
			if (n < 59) close(fd);
		}
		_exit(0);
	}
	while (wait(&value) > 0) need(!value);
	put(POLL, chosen);
	need(!scans(200));
	close(daemon);

	/* The last masked reader leaves nothing behind for the next one. */
	close(pad);
	pad = reader(event0);
	need(scans(100));
	puts("sticks rest without a reader");
}

int main(void)
{
	double press[N], release[N];
	int value, clock = CLOCK_MONOTONIC;
	char name[64] = "";

	setvbuf(stdout, NULL, _IONBF, 0);
	mount("sysfs", "/sys", "sysfs", 0, NULL);
	mount("dev", "/dev", "devtmpfs", 0, NULL);
	pad = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
	line_fd = open(BENCH "line", O_WRONLY);
	need(pad >= 0 && line_fd >= 0);
	need(ioctl(pad, EVIOCGNAME(sizeof(name)), name) > 0 && !strcmp(name, "H700 Gamepad"));
	need(!ioctl(pad, EVIOCSCLOCKID, &clock));
	wait_ms(50);

	for (int i = 0; i < N; i++) {
		int line = i % 17;
		double at = drive(line, 1);
		/* One millisecond of contact bounce on both edges. */
		wait_ms(.5), drive(line, 0), wait_ms(.5), drive(line, 1);
		int stalled = now() - at > 4;
		double stamp = event(EV_KEY, &value, 100);
		need(stamp && value == 1);
		press[i] = stamp - at;
		wait_ms(20);
		at = drive(line, 0);
		wait_ms(.5), drive(line, 1), wait_ms(.5);
		double last = drive(line, 0);
		stalled |= now() - at > 4;
		if (stalled) {
			redo();
			i--;
			continue;
		}
		stamp = event(EV_KEY, &value, 100);
		need(stamp && value == 0);
		release[i] = stamp - last;
		need(release[i] > 4.5);
		need(!event(EV_KEY, &value, 20));
	}
	show("press", press);
	show("release, last edge", release);

	/* A blip in a held button and a stray pulse on a resting one. */
	drive(3, 1);
	need(event(EV_KEY, &value, 100) && value == 1);
	wait_ms(20);
	drive(3, 0), wait_ms(1), drive(3, 1);
	need(!event(EV_KEY, &value, 30));
	drive(3, 0);
	need(event(EV_KEY, &value, 100) && value == 0);
	/* Two buttons down together both arrive. */
	wait_ms(20);
	drive(4, 1), drive(5, 1);
	need(event(EV_KEY, &value, 100) && event(EV_KEY, &value, 100) && value == 1);
	/* Closing with a timer pending, then reopening on the new state. */
	drive(4, 0);
	close(pad);
	wait_ms(20);
	pad = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
	need(pad >= 0 && !ioctl(pad, EVIOCSCLOCKID, &clock));
	unsigned char keys[KEY_MAX / 8 + 1] = {0};
	int held = 0;
	need(ioctl(pad, EVIOCGKEY(sizeof(keys)), keys) >= 0);
	for (unsigned i = 0; i < sizeof(keys); i++)
		held += __builtin_popcount(keys[i]);
	need(held == 1);
	drive(5, 0);
	need(event(EV_KEY, &value, 100) && value == 0);

	/* The driver's own choice first, then what a write to poll gives. */
	int fd = open(POLL, O_RDONLY);
	need(fd >= 0 && read(fd, name, sizeof(name)) > 0);
	int chosen = atoi(name);
	stick(10);
	stick(5);
	double period = stick(chosen);
	printf("driver default: poll=%d\n", chosen);
	put(POLL, 0);
	int before = conversions();
	wait_ms(50);
	need(conversions() == before);
	put(POLL, chosen);
	if (CHECK_SCANS) {
		need(period < 8);
		check_demand(chosen);
	}
	printf("%d rounds repeated after a stall\n", redone);
	puts("PASS gamepad guest");
	reboot(RB_POWER_OFF);
	for (;;) pause();
}
