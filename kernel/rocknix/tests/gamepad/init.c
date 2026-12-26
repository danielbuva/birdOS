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
#include <time.h>
#include <unistd.h>

#include "../../../../apps/kit/bird-held.h"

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

/* The line's next change happens while it is next read, and nothing tells. */
static void hide(int line)
{
	put(BENCH "hide", line);
}

/* How long after its press a button let go unseen stays down. 0: for good. */
static double stuck(int line)
{
	int value;
	double at = drive(line, 1);
	double stamp = event(EV_KEY, &value, 100);

	need(stamp && value == 1);
	hide(line);	/* the read 5 ms later sees the old level */
	stamp = event(EV_KEY, &value, 1000);
	need(!stamp || !value);
	return stamp ? stamp - at : 0;
}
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

/* What one press or release reports: "key CODE VALUE" and "axis X Y" lines up
 * to its sync. The stick's own polls stay silent while it rests. */
static double report(int *key, int *value, int *x, int *y)
{
	struct pollfd p = { pad, POLLIN, 0 };
	struct input_event e;
	struct input_absinfo info;
	double stamp = 0;

	*key = 0;
	while (poll(&p, 1, 100) == 1) {
		need(read(pad, &e, sizeof(e)) == sizeof(e));
		if (e.type == EV_KEY)
			*key = e.code, *value = e.value;
		else if (e.type == EV_SYN) {
			stamp = e.input_event_sec * 1e3 + e.input_event_usec / 1e3;
			break;
		}
	}
	need(!ioctl(pad, EVIOCGABS(ABS_X), &info));
	*x = info.value;
	need(!ioctl(pad, EVIOCGABS(ABS_Y), &info));
	*y = info.value;
	return stamp;
}

/* The D-pad as the left stick (docs/DPAD_STICK.md). Lines 13 to 16 are up,
 * down, left and right, line 10 is Menu. */
static void dpad(void)
{
	const char *mode = "/sys/devices/platform/pad/dpad_stick";
	double ms[N];
	int key, value, x, y;

	while (event(EV_KEY, &value, 30)) {}
	put(mode, 1);
	/* As fast as any press: the same interrupt, the same first edge. */
	for (int i = 0; i < N; i++) {
		double at = drive(13, 1), stamp = report(&key, &value, &x, &y);
		need(stamp && !key && !x && y == -1800);
		ms[i] = stamp - at;
		wait_ms(12);
		drive(13, 0);
		need(report(&key, &value, &x, &y) && !key && !x && !y);
		wait_ms(12);
	}
	show("stick press", ms);
	drive(13, 1);
	need(report(&key, &value, &x, &y) && !x && y == -1800);
	drive(16, 1);
	need(report(&key, &value, &x, &y) && !key && x == 1272 && y == -1272);
	/* Off while held: the releases still centre it. */
	put(mode, 0);
	wait_ms(12);
	drive(13, 0);
	need(report(&key, &value, &x, &y) && x == 1800 && !y);
	drive(16, 0);
	need(report(&key, &value, &x, &y) && !key && !x && !y);
	/* On while held: it stays a button. */
	drive(14, 1);
	need(report(&key, &value, &x, &y) && key == BTN_DPAD_DOWN && value == 1);
	put(mode, 1);
	drive(14, 0);
	need(report(&key, &value, &x, &y) && key == BTN_DPAD_DOWN && !value && !y);
	/* With Menu held, and while somebody has the pad for itself. */
	drive(10, 1);
	need(report(&key, &value, &x, &y) && key == BTN_MODE);
	drive(15, 1);
	need(report(&key, &value, &x, &y) && key == BTN_DPAD_LEFT && !x);
	drive(15, 0);
	need(report(&key, &value, &x, &y));
	drive(10, 0);
	need(report(&key, &value, &x, &y));
	need(!ioctl(pad, EVIOCGRAB, 1));
	wait_ms(12);
	drive(15, 1);
	need(report(&key, &value, &x, &y) && key == BTN_DPAD_LEFT && !x);
	drive(15, 0);
	need(report(&key, &value, &x, &y));
	need(!ioctl(pad, EVIOCGRAB, 0));
	/* Let go while the pad is closed: centred when it opens again. */
	wait_ms(12);
	drive(16, 1);
	need(report(&key, &value, &x, &y) && x == 1800);
	close(pad);
	drive(16, 0);
	wait_ms(20);
	pad = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
	int clock = CLOCK_MONOTONIC;
	need(pad >= 0 && !ioctl(pad, EVIOCSCLOCKID, &clock));
	struct input_absinfo info;
	need(!ioctl(pad, EVIOCGABS(ABS_X), &info) && !info.value);
	/* Two readers: the game holds the pad open, the in-game menu takes it,
	 * and only once a held direction has been let go, or the game never
	 * hears of it. A diagonal counts too. */
	put(mode, 1);
	wait_ms(12);
	int menu = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
	need(menu >= 0 && nothing_held(menu));
	/* Each step: the line changes, the game reads all there is, then look. */
	static const struct { int line, level, x, y; } steps[] = {
		{ 16, 1, 1800, 0 }, { 13, 1, 1272, -1272 }, { 13, 0, 1800, 0 }, { 16, 0, 0, 0 },
	};
	for (size_t i = 0; i < sizeof(steps) / sizeof(*steps); i++) {
		wait_ms(12);
		drive(steps[i].line, steps[i].level);
		wait_ms(12);
		while (report(&key, &value, &x, &y)) {}
		need(x == steps[i].x && y == steps[i].y && nothing_held(menu) == (!x && !y));
	}
	need(!ioctl(menu, EVIOCGRAB, 1) && !ioctl(menu, EVIOCGRAB, 0));
	close(menu);
	put(mode, 0);
	puts("the D-pad is a stick and a D-pad again");
}

/* Returns the real time between scans of the four axes. */
static double stick(int interval, int from, int to)
{
	double ms[N];
	char name[32];
	int value;
	put(POLL, interval);
	put(BENCH "sample", from);
	int first = conversions();
	double start = now();
	wait_ms(900);
	double period = (now() - start) * 4 / (conversions() - first);
	for (int i = 0; i < N; i++) {
		wait_ms(20 + rand() % 2000 / 100.0);	/* whole periods of every rate here */
		while (event(EV_ABS, &value, 0)) {}
		double at = now();
		put(BENCH "sample", i & 1 ? from : to);
		double stamp = event(EV_ABS, &value, 200);
		need(stamp);
		ms[i] = stamp - at;
		if (ms[i] <= 0) {	/* the tail of the previous movement */
			redo();
			put(BENCH "sample", i & 1 ? to : from);
			i--;
		}
	}
	sprintf(name, "stick, poll=%d%s", interval, from == 2000 ? "" : ", held");
	show(name, ms);
	printf("%-22s every %.2f ms\n", "  scans", period);
	put(BENCH "sample", 2000);
	return period;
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
	/* Let go while the driver reads the held line: no edge, no interrupt. */
	wait_ms(20);
	double late[3];
	for (int i = 0; i < 3; i++) {
		late[i] = stuck(6 + i);
		if (!late[i]) {
			printf("FAIL button %d stays down after an unseen release\n", 6 + i);
			fail("stuck button");
		}
		need(late[i] < 200 && !event(EV_KEY, &value, 20));
	}
	printf("unseen release         after %.1f, %.1f, %.1f ms\n", late[0], late[1], late[2]);
	/* The same while the pad is opened with a button already held. */
	drive(9, 1);
	need(event(EV_KEY, &value, 100) && value == 1);
	wait_ms(20);
	close(pad);
	hide(9);
	pad = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
	need(pad >= 0 && !ioctl(pad, EVIOCSCLOCKID, &clock));
	{
		unsigned char now_keys[KEY_MAX / 8 + 1] = {0};
		int still = 0;
		wait_ms(200);
		need(ioctl(pad, EVIOCGKEY(sizeof(now_keys)), now_keys) >= 0);
		for (unsigned i = 0; i < sizeof(now_keys); i++)
			still += __builtin_popcount(now_keys[i]);
		need(!still);
		while (event(EV_KEY, &value, 0)) {}
	}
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

	dpad();

	if (!STICKS) {
		/* Whatever the ADC input floats to, no axis moves and nothing reads it. */
		struct input_absinfo axis;
		int before = conversions(), codes[] = { ABS_X, ABS_Y, ABS_RX, ABS_RY };
		need(access(POLL, F_OK));
		for (int i = 0; i < 8; i++) {
			put(BENCH "sample", i & 1 ? 4000 : 100);
			need(!event(EV_ABS, &value, 30));
		}
		for (int i = 0; i < 4; i++)
			need(!ioctl(pad, EVIOCGABS(codes[i]), &axis) && !axis.value && axis.maximum == 1800);
		need(conversions() == before);
		puts("PASS gamepad guest");
		reboot(RB_POWER_OFF);
		for (;;) pause();
	}
	/* The driver's own choice first, then what a write to poll gives. */
	int fd = open(POLL, O_RDONLY);
	need(fd >= 0 && read(fd, name, sizeof(name)) > 0);
	int chosen = atoi(name);
	stick(10, 2000, 2600);
	stick(5, 2000, 2600);
	double period = stick(chosen, 2000, 2600);
	double fast = stick(chosen, 2600, 2900);
	printf("driver default: poll=%d\n", chosen);
	/* A pause ends the scans between two polls as well. */
	put(BENCH "sample", 2600);
	wait_ms(50);
	put(POLL, 0);
	wait_ms(10);
	int before = conversions();
	wait_ms(50);
	need(conversions() == before);
	/* Closing between two polls with a stick held out. */
	put(POLL, chosen);
	for (int i = 0; i < 50; i++) {
		wait_ms(7 + i % 7);
		close(pad);
		before = conversions();
		wait_ms(8);
		need(conversions() == before);
		pad = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
		need(pad >= 0);
		put(BENCH "sample", i & 1 ? 2900 : 2000);
	}
	put(BENCH "sample", 2000);
	if (CHECK_SCANS)
		need(period < 8 && fast < 8);
	printf("%d rounds repeated after a stall\n", redone);
	puts("PASS gamepad guest");
	reboot(RB_POWER_OFF);
	for (;;) pause();
}
