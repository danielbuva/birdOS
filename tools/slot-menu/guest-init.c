/* SPDX-License-Identifier: GPL-3.0-or-later
 * PID 1 of an emulated handheld for the cartridge shelf menu: check-guest.py builds and runs it.
 * It plays bird-init's part of the menu contract, presses buttons on a stand-in H700 pad and
 * copies the panel's memory to /dev/vdb.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <poll.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int pad, shots;
static const unsigned char *fb;
static size_t stride;
static void nap(int ms) { struct timespec t = { ms / 1000, ms % 1000 * 1000000L }; while (nanosleep(&t, &t) && errno == EINTR); }
static double now(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void say(const char *f, ...)
{
	va_list a;
	va_start(a, f);
	printf("GUEST ");
	vprintf(f, a);
	printf("\n");
	fflush(stdout);
	va_end(a);
}
static void ev(int type, int code, int value)
{
	struct input_event e = { .type = type, .code = code, .value = value };
	if (write(pad, &e, sizeof e) < 0) say("pad write failed");
}
static void key(int code, int down) { ev(EV_KEY, code, down); ev(EV_SYN, 0, 0); }
static void tap(int code) { key(code, 1); nap(50); key(code, 0); }
static void shot(const char *name)
{
	static int out = -1;
	if (out < 0) out = open("/dev/vdb", O_WRONLY);
	for (int y = 0; y < 480; y++)
		if (pwrite(out, fb + y * stride, 2880, (shots * 480L + y) * 2880) != 2880) say("shot failed");
	fsync(out);
	say("shot %d %s", shots++, name);
}
static unsigned long sum(void)
{
	unsigned long h = 5381;
	for (int y = 0; y < 480; y++)
		for (int x = 0; x < 720; x += 3) h = h * 33 + ((const unsigned *)(fb + y * stride))[x];
	return h;
}
/* ms from a press until the picture in the panel's memory changes */
static double answer(int code)
{
	unsigned long before = sum();
	double t = now();
	key(code, 1);
	while (sum() == before && now() - t < 1000);
	t = now() - t;
	nap(40);
	key(code, 0);
	return t;
}
static void usage(int pid, const char *when)
{
	char p[64], b[256], line[600] = "";
	FILE *f;
	unsigned long u = 0, s = 0;
	snprintf(p, sizeof p, "/proc/%d/stat", pid);
	if ((f = fopen(p, "r"))) {
		if (fscanf(f, "%*d %*s %*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %lu %lu", &u, &s) != 2) u = 0;
		fclose(f);
	}
	snprintf(p, sizeof p, "/proc/%d/status", pid);
	if ((f = fopen(p, "r"))) {
		while (fgets(b, sizeof b, f))
			if (!strncmp(b, "voluntary", 9) || !strncmp(b, "RssAnon", 7) || !strncmp(b, "RssFile", 7)) {
				b[strcspn(b, "\n")] = 0;
				strcat(line, b), strcat(line, " ");
			}
		fclose(f);
	}
	say("usage %s ticks=%lu %s", when, u + s, line);
}
static void cat(const char *p)
{
	char b[2048];
	int fd = open(p, O_RDONLY);
	long n = fd < 0 ? -1 : read(fd, b, sizeof b - 1);
	if (n < 0) { say("%s: missing", p); return; }
	b[n] = 0;
	for (char *l = strtok(b, "\n"); l; l = strtok(0, "\n")) say("%s: %s", p, l);
	close(fd);
}
static void copy(const char *a, const char *b)
{
	static char d[1 << 20];
	int i = open(a, O_RDONLY), o = open(b, O_WRONLY | O_CREAT, 0755);
	long n = read(i, d, sizeof d);
	if (n < 0 || write(o, d, n) != n) say("copy failed, WRONG");
	close(i), close(o);
}
static int start(const char *path, const char *log)
{
	int pid = fork();
	if (!pid) {
		int fd = open(log, O_WRONLY | O_CREAT | O_TRUNC, 0600);
		dup2(fd, 1), dup2(fd, 2);
		execl(path, path, (char *)0);
		_exit(127);
	}
	return pid;
}
static int place(void)
{
	unsigned v[7] = { 0 };
	int fd = open("/storage/bird-data/Bird/state/slot-menu.bin", O_RDONLY);
	if (fd < 0 || read(fd, v, sizeof v) != sizeof v) say("no saved place, WRONG");
	close(fd);
	return (int)v[3 + v[2]];
}
static long card_kb(void)
{
	long n = 0;
	FILE *f = fopen("/sys/block/vda/stat", "r");
	if (!f || fscanf(f, "%*d %*d %ld", &n) != 1) say("no card numbers");
	if (f) fclose(f);
	return n / 2;
}
static int wait_for(const char *p, int ms) { while (access(p, F_OK) && ms-- > 0) nap(1); return !access(p, F_OK); }
static void module(const char *p)
{
	int fd = open(p, O_RDONLY);
	if (syscall(SYS_finit_module, fd, "", 0)) say("module %s: %s", p, strerror(errno));
	close(fd);
}
static void make_pad(void)
{
	static const int b[] = { 304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 544, 545, 546, 547 };
	struct uinput_setup u = { .id = { .bustype = BUS_HOST }, .name = "H700 Gamepad" };
	char name[64] = "", p[300];
	pad = open("/dev/uinput", O_WRONLY);
	ioctl(pad, UI_SET_EVBIT, EV_KEY);
	for (unsigned i = 0; i < sizeof b / sizeof *b; i++) ioctl(pad, UI_SET_KEYBIT, b[i]);
	ioctl(pad, UI_DEV_SETUP, &u);
	ioctl(pad, UI_DEV_CREATE);
	ioctl(pad, UI_GET_SYSNAME(sizeof name), name);
	nap(100);
	for (int i = 0; i < 8; i++) {
		char d[32];
		int maj, min;
		FILE *f;
		snprintf(p, sizeof p, "/sys/class/input/%s/event%d/dev", name, i);
		if (!(f = fopen(p, "r"))) continue;
		if (fscanf(f, "%d:%d", &maj, &min) == 2 && i != 4) {
			snprintf(d, sizeof d, "/dev/input/event4");
			unlink(d);
			mknod(d, S_IFCHR | 0600, makedev(maj, min));
		}
		fclose(f);
	}
}

int main(void)
{
	struct fb_fix_screeninfo fix;
	int fd, st, pid, ready;
	mount("proc", "/proc", "proc", 0, 0), mount("sysfs", "/sys", "sysfs", 0, 0), mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
	mount("run", "/run", "tmpfs", 0, 0);
	fd = open("/dev/console", O_RDWR), dup2(fd, 0), dup2(fd, 1), dup2(fd, 2);
	mkdir("/run/bird", 0700), mkdir("/sysroot", 0755);
	mount("root", "/sysroot", "tmpfs", 0, 0), mkdir("/sysroot/storage", 0755);
	module("/m/virtio_dma_buf.ko"), module("/m/virtio-gpu.ko");
	if (!wait_for("/dev/fb0", 5000)) say("no display");
	mkfifo("/run/bird/bird-storage-ready", 0600);
	fd = open("/dev/fb0", O_RDWR);
	ioctl(fd, FBIOGET_FSCREENINFO, &fix);
	stride = fix.line_length;
	fb = mmap(0, fix.smem_len, PROT_READ, MAP_SHARED, fd, 0);

	/* The pad arrives late, as on the handheld: no ready marker may appear before it. */
	pid = start("/opt/bird/bird-launcher", "/run/bird/initramfs-launcher.log");
	nap(700);
	say("marker before the pad: %s", access("/run/bird/bird-first-frame-ready", F_OK) ? "no" : "YES, WRONG");
	shot("first picture");
	make_pad();
	say("marker after the pad: %s", wait_for("/run/bird/bird-first-frame-ready", 3000) ? "yes" : "NO, WRONG");
	nap(2600);
	usage(pid, "idle-before");
	nap(4000);
	usage(pid, "idle-after-4s");
	if (!getenv("still")) {
		say("press to picture before the card: %.1f ms", answer(BTN_DPAD_RIGHT));
		nap(500), shot("moved before the card");
		tap(BTN_DPAD_RIGHT), nap(500), shot("moved further before the card");
	}


	if (mount("/dev/vda", "/sysroot/storage", "ext4", 0, 0)) say("card: %s", strerror(errno));
	ready = open("/run/bird/bird-storage-ready", O_RDWR | O_NONBLOCK);
	if (write(ready, "ready\n", 6) != 6) say("ready failed");
	say("card answered: %s", wait_for("/run/bird/bird-storage-anchor-ready", 3000) ? "yes" : "NO, WRONG");
	/* the real root moves in and the early files go, as init does it */
	static const char *const keep[] = { "run", "dev", "proc", "sys" };
	copy("/opt/bird/bird-launcher-final", "/sysroot/bird-launcher-final");
	for (int i = 0; i < 4; i++) {
		char a[32], b[32];
		snprintf(a, sizeof a, "/%s", keep[i]), snprintf(b, sizeof b, "/sysroot/%s", keep[i]);
		mkdir(b, 0755);
		if (mount(a, b, 0, MS_MOVE, 0)) say("move %s: %s", a, strerror(errno));
	}
	unlink("/opt/bird/bird-launcher"), unlink("/opt/bird/slot-first.pack"), unlink("/opt/bird/slot-carts.pack");
	if (chdir("/sysroot") || mount(".", "/", 0, MS_MOVE, 0) || chroot(".") || chdir("/")) say("root did not move, WRONG");
	nap(1000);
	say("read from the card before the applications are up: %ld KB", card_kb());
	close(open("/run/bird/application-contract-ready", O_WRONLY | O_CREAT, 0600));
	nap(1500);
	say("read after: %ld KB", card_kb());
	shot("card arrived");
	for (int i = 0; i < 6; i++) tap(BTN_DPAD_RIGHT), nap(30);
	nap(600), shot("six quick steps");
	/* a press in the middle of a movement */
	key(BTN_DPAD_LEFT, 1), nap(80), key(BTN_DPAD_LEFT, 0);
	say("press during a movement to picture: %.1f ms", answer(BTN_DPAD_LEFT));
	nap(500);
	tap(BTN_START), nap(900), shot("picker");
	tap(BTN_DPAD_RIGHT), nap(400), tap(BTN_EAST), nap(700);
	tap(BTN_NORTH), nap(300), tap(BTN_WEST), nap(500), shot("chip chosen and heart");
	tap(BTN_MODE), nap(400), shot("menu");
	tap(BTN_SOUTH), nap(600);
	tap(BTN_DPAD_DOWN), nap(900), shot("next letter");
	tap(BTN_DPAD_UP), nap(2600);
	usage(pid, "idle-before");
	nap(4000);
	usage(pid, "idle-after-4s");
	/* a short press after a pause is one step, not a held button */
	int before = place();
	tap(BTN_DPAD_RIGHT), nap(3500);
	int moved = place() - before;
	say("steps for one press after a pause: %d%s", moved, moved == 1 ? "" : " WRONG");
	unsigned long still = sum();
	key(BTN_START, 1), nap(50), key(BTN_START, 0), nap(40);
	unsigned long early = sum();
	nap(900);
	say("picker after a pause %s", early != still && early != sum() ? "moves" : "jumps, WRONG");
	tap(BTN_SOUTH), nap(900);
	key(BTN_EAST, 1);
	double t = now();
	waitpid(pid, &st, 0);
	say("game asked for after %.1f ms, exit %d", now() - t, WIFEXITED(st) ? WEXITSTATUS(st) : -1);
	key(BTN_EAST, 0);
	cat("/run/bird/bird-launch-request"), cat("/run/bird/bird-launch-action");
	nap(200), shot("cartridge going in after the menu ended");
	nap(1500);
	st = 0;
	while (waitpid(-1, &st, WNOHANG) > 0) say("the drawing child ended, exit %d", WEXITSTATUS(st));
	cat("/run/bird/initramfs-launcher.log");

	/* back from the game */
	unlink("/run/bird/bird-first-frame-ready"), unlink("/run/bird/bird-launch-request");
	fd = open("/run/bird/slot-menu.return", O_WRONLY | O_CREAT, 0600);
	if (write(fd, "1", 1) != 1) say("return note failed");
	close(fd);
	pid = start("/bird-launcher-final", "/run/bird/final.log");
	wait_for("/run/bird/bird-first-frame-ready", 3000);
	shot("coming back");
	nap(1500), shot("back on the shelf");
	cat("/run/bird/final.log");
	st = 0;
	say("state on the card: %s", access("/storage/bird-data/Bird/state/slot-menu.bin", F_OK) ? "NO, WRONG" : "yes");
	say("menu still running: %s", waitpid(pid, &st, WNOHANG) == 0 ? "yes" : "NO, WRONG");
	say("done");
	sync();
	reboot(RB_POWER_OFF);
	return 0;
}
