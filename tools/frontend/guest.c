/* SPDX-License-Identifier: GPL-2.0-or-later
 * PID 1 of the emulated handheld in which check.py runs a menu. It does what bird-early.sh and
 * supervisor.sh do around one: the pad and the card come late, the root moves, the menu leaves
 * and starts again. It says on the console what it saw; "WRONG" fails the check.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <signal.h>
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

#define RUN "/run/bird/"
#define FRAME RUN "bird-first-frame-ready"
#define ACTION RUN "bird-launch-action"
#define REQUEST RUN "bird-launch-request"
#define LINE 720
static int pad, shots, shot_file;
static const unsigned *screen;
static size_t stride;

static double now(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void nap(int ms) { struct timespec t = { ms / 1000, ms % 1000 * 1000000L }; while (nanosleep(&t, &t) && errno == EINTR) {} }
static void say(const char *format, ...)
{
	va_list list;
	va_start(list, format);
	printf("GUEST ");
	vprintf(format, list);
	printf("\n");
	fflush(stdout);
	va_end(list);
}
static void must(int ok, const char *what) { say("%s: %s", what, ok ? "yes" : "NO, WRONG"); }
static int exists(const char *path) { return !access(path, F_OK); }
static double wait_for(const char *path, int ms)
{
	double start = now();
	while (!exists(path) && now() - start < ms) usleep(500);
	return exists(path) ? now() - start : -1;
}
static char *text_of(const char *path, char *text, size_t size)
{
	int fd = open(path, O_RDONLY);
	long got = fd < 0 ? 0 : read(fd, text, size - 1);
	if (fd >= 0) close(fd);
	text[got > 0 ? got : 0] = 0;
	return text;
}

static void event(int type, int code, int value)
{
	struct input_event e = { .type = type, .code = code, .value = value };
	if (write(pad, &e, sizeof e) != sizeof e) say("the pad failed, WRONG");
}
static void key(int code, int down) { event(EV_KEY, code, down); event(EV_SYN, 0, 0); }
static int code_of(char c)
{
	static const struct { char name; short code; } codes[] = {
		{ 'u', BTN_DPAD_UP }, { 'd', BTN_DPAD_DOWN }, { 'l', BTN_DPAD_LEFT }, { 'r', BTN_DPAD_RIGHT },
		{ 'a', BTN_EAST }, { 'b', BTN_SOUTH }, { 'x', BTN_NORTH }, { 'y', BTN_WEST },
		{ 'm', BTN_MODE }, { 's', BTN_START }, { 'e', BTN_SELECT }, { 'L', BTN_TL }, { 'R', BTN_TR },
	};
	for (size_t i = 0; i < sizeof codes / sizeof *codes; i++) if (codes[i].name == c) return codes[i].code;
	return 0;
}
static void press(const char *keys)
{
	for (; *keys; keys++) key(code_of(*keys), 1), nap(40), key(code_of(*keys), 0), nap(160);
}

static unsigned long picture(void)
{
	unsigned long sum = 5381;
	for (int y = 0; y < 480; y++) for (int x = 0; x < LINE; x++) sum = sum * 33 + (screen[y * stride + x] & 0xffffff);
	return sum;
}
static void shot(const char *name)
{
	for (int y = 0; y < 480; y++)
		if (pwrite(shot_file, screen + y * stride, LINE * 4, (shots * 480L + y) * LINE * 4) != LINE * 4) say("shot failed, WRONG");
	say("shot %d %s", shots++, name);
}

static int start(const char *path)
{
	int pid = fork();
	if (!pid) {
		int log = open(RUN "menu.log", O_WRONLY | O_CREAT | O_APPEND, 0600);
		dup2(log, 1), dup2(log, 2);
		execl(path, path, (char *)0);
		_exit(127);
	}
	return pid;
}
/* Its exit status, 1000 and the signal, or -1 if it is still there after ms. */
static int ended(int pid, int ms)
{
	int status;
	double start = now();
	for (;; usleep(500)) {
		if (waitpid(pid, &status, WNOHANG) == pid)
			return WIFEXITED(status) ? WEXITSTATUS(status) : 1000 + WTERMSIG(status);
		if (now() - start > ms) return -1;
	}
}
static int wakes(int pid)
{
	char path[64], text[4096], *at;
	snprintf(path, sizeof path, "/proc/%d/status", pid);
	at = strstr(text_of(path, text, sizeof text), "\nvoluntary_ctxt_switches:");
	return at ? atoi(at + 25) : -1;
}
static void must_rest(int pid)
{
	int before = wakes(pid);
	nap(4000);
	before = wakes(pid) - before;
	say("wake-ups in 4 quiet seconds: %d%s", before, before > 1 ? " WRONG" : "");
}

/* "keys=status": the keys must end the menu with that status. */
static void leaves(int pid, const char *plan, int early)
{
	char keys[64], text[1100], name[80];
	int want, got;
	if (sscanf(plan, "%63[^=]=%d", keys, &want) != 2) { say("bad plan %s, WRONG", plan); return; }
	unlink(REQUEST), unlink(ACTION);
	press(keys);
	got = ended(pid, 1500);
	say("%s after %s: %d%s", early ? "early" : "later", keys, got, got == want ? "" : " WRONG");
	if (got < 0) shot("did not leave"), kill(pid, SIGKILL), ended(pid, 1000);
	snprintf(name, sizeof name, "left after %s", keys);
	shot(name);
	if (early) say("action file: %s", atoi(text_of(ACTION, text, sizeof text)) == want && strlen(text) == 3 ? "yes" : "NO, WRONG");
	if (want == 10 || want == 23) {
		int lines = 0;
		char *path = text_of(REQUEST, text, sizeof text);
		for (char *c = text; *c; c++) if (*c == '\n' && ++lines < 4 && want == 10) path = c + 1;
		if (*path) path[strcspn(path, "\n")] = 0;
		say("asks for %s%s", path, lines == (want == 10 ? 4 : 1) && (want == 23 || exists(path)) ? "" : " WRONG");
	}
}

/* As after a restart: no menu has left anything in /run. */
static void forget(void)
{
	DIR *folder = opendir(RUN);
	for (struct dirent *file; (file = readdir(folder));)
		if (file->d_type == DT_REG && strcmp(file->d_name, "menu.log")) unlinkat(dirfd(folder), file->d_name, 0);
	closedir(folder);
}

static void module(const char *path)
{
	int fd = open(path, O_RDONLY);
	if (syscall(SYS_finit_module, fd, "", 0)) say("module %s: %s, WRONG", path, strerror(errno));
	close(fd);
}
static void make_pad(void)
{
	static const char all[] = "udlrabxymseLR";
	struct uinput_setup setup = { .id = { .bustype = BUS_HOST, .vendor = 0x484b, .product = 0x14df, .version = 0x100 }, .name = "H700 Gamepad" };
	char name[64] = "", path[300];
	pad = open("/dev/uinput", O_WRONLY);
	ioctl(pad, UI_SET_EVBIT, EV_KEY);
	for (const char *c = all; *c; c++) ioctl(pad, UI_SET_KEYBIT, code_of(*c));
	ioctl(pad, UI_DEV_SETUP, &setup);
	ioctl(pad, UI_DEV_CREATE);
	ioctl(pad, UI_GET_SYSNAME(sizeof name), name);
	for (int i = 0; i < 16; i++) {
		int major, minor;
		snprintf(path, sizeof path, "/sys/class/input/%s/event%d/dev", name, i);
		FILE *file = fopen(path, "r");
		if (!file) continue;
		if (fscanf(file, "%d:%d", &major, &minor) == 2 && i != 4) {
			unlink("/dev/input/event4");
			mknod("/dev/input/event4.new", S_IFCHR | 0600, makedev(major, minor));
			rename("/dev/input/event4.new", "/dev/input/event4");
		}
		fclose(file);
	}
}

int main(void)
{
	static const char *const keep[] = { "run", "dev", "proc", "sys" };
	static char plans[2048], text[256];
	struct fb_fix_screeninfo fix;
	unsigned long before;
	double took;
	int fd, pid;
	char *first, *rest;
	mount("proc", "/proc", "proc", 0, 0), mount("sysfs", "/sys", "sysfs", 0, 0), mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
	mount("run", "/run", "tmpfs", 0, 0);
	fd = open("/dev/console", O_RDWR), dup2(fd, 0), dup2(fd, 1), dup2(fd, 2);
	mkdir("/run/bird", 0700);
	mount("root", "/sysroot", "tmpfs", 0, 0);
	module("/m/virtio_dma_buf.ko"), module("/m/virtio-gpu.ko");
	must(wait_for("/dev/fb0", 5000) >= 0, "the screen is there");
	mkfifo(RUN "bird-storage-ready", 0600);
	fd = open("/dev/fb0", O_RDWR);
	ioctl(fd, FBIOGET_FSCREENINFO, &fix);
	stride = fix.line_length / 4;
	screen = mmap(0, fix.smem_len, PROT_READ, MAP_SHARED, fd, 0);
	shot_file = open("/dev/vdb", O_WRONLY);
	text_of("/plans", plans, sizeof plans);
	first = strtok_r(plans, "\n", &rest);

	pid = start("/opt/bird/bird-launcher");
	nap(700);
	must(!exists(FRAME), "no marker before the buttons work");
	make_pad();
	must((took = wait_for(FRAME, 3000)) >= 0, "marker once they do");
	nap(300);
	text_of(FRAME, text, sizeof text);
	text[strcspn(text, "\n")] = 0;
	say("its name: %s", *text ? text : "none, so it is ours");
	shot("before the card");
	nap(2500);
	must_rest(pid);
	before = picture();
	key(BTN_DPAD_DOWN, 1);
	for (took = now(); picture() == before && now() - took < 1000;) {}
	say("a press before the card shows after %.0f ms%s", now() - took, picture() != before ? "" : " WRONG");
	key(BTN_DPAD_DOWN, 0), nap(100), press("u");

	mkdir("/storage", 0755);
	if (mount("/dev/vda", "/storage", "ext4", 0, 0))
		say("card: %s, WRONG", strerror(errno));
	fd = open(RUN "bird-storage-ready", O_RDWR | O_NONBLOCK);
	if (write(fd, "ready\n", 6) != 6) say("storage signal failed, WRONG");
	took = wait_for(RUN "bird-storage-anchor-ready", 500);
	nap(1);
	say("holds the card after %.0f ms%s", took, took >= 0 && *text_of(RUN "bird-storage-anchor-ready", text, sizeof text) ? "" : " WRONG");
	close(open(RUN "application-contract-ready", O_WRONLY | O_CREAT, 0644));
	mkdir("/sysroot/storage", 0755);
	if (mount("/storage", "/sysroot/storage", 0, MS_MOVE, 0)) say("move the card: %s, WRONG", strerror(errno));
	/* The root moves and the early files go, as switch_root does it. */
	mkdir("/sysroot/menu", 0755);
	if (mount("/later", "/sysroot/menu", 0, MS_BIND, 0)) say("later menu: %s, WRONG", strerror(errno));
	for (int i = 0; i < 4; i++) {
		char from[32], to[32];
		snprintf(from, sizeof from, "/%s", keep[i]), snprintf(to, sizeof to, "/sysroot/%s", keep[i]);
		mkdir(to, 0755);
		if (mount(from, to, 0, MS_MOVE, 0)) say("move %s: %s, WRONG", from, strerror(errno));
	}
	unlink("/opt/bird/bird-launcher");
	if (chdir("/sysroot") || mount(".", "/", 0, MS_MOVE, 0) || chroot(".") || chdir("/")) say("the root did not move, WRONG");
	nap(1500);
	must(ended(pid, 0) == -1, "still running in the new root");
	shot("with the card");
	nap(1500);
	must_rest(pid);
	leaves(pid, first, 1);

	/* Every plan in a menu of its own. Pressing A at once must do the same again: it is back at
	 * its place, and what it asked for did not depend on how it got there. */
	for (char *plan = first; plan; plan = strtok_r(0, "\n", &rest)) {
		char again[32];
		if (plan != first) {
			forget();
			pid = start("/menu/bird-launcher");
			must(wait_for(FRAME, 1000) >= 0, "later menu is up");
			leaves(pid, plan, 0);
		}
		unlink(FRAME);
		pid = start("/menu/bird-launcher");
		took = wait_for(FRAME, 1000);
		say("back after %.0f ms%s", took, took < 0 ? " WRONG" : "");
		nap(300);
		shot("back");
		snprintf(again, sizeof again, "a%s", strchr(plan, '='));
		leaves(pid, again, 0);
		unlink(FRAME);
		pid = start("/menu/bird-launcher"), wait_for(FRAME, 1000), press("bbbbbb");
		must(ended(pid, 0) == -1, "B leads home and stays");
		nap(200), shot("home");
		if (plan == first) nap(2500), must_rest(pid);
		kill(pid, SIGTERM);
		must(ended(pid, 1000) == 1000 + SIGTERM, "ends when it is told to");
	}
	fd = open(RUN "menu.log", O_RDONLY);
	for (long got; (got = read(fd, text, sizeof text)) > 0;) if (write(1, text, got) < 0) break;
	say("done");
	sync();
	reboot(RB_POWER_OFF);
	return 0;
}
