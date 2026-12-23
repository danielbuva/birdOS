/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The guest half of check-overlay-upper.py: an overlay on ext4, mounted, used, left dirty and mounted again. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#define OPT "lowerdir=/l,upperdir=/u/up,workdir=/u/wk"
#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s (%s)\n", __LINE__, #x, strerror(errno)); end(1); } } while (0)
static void end(int bad) { printf(bad ? "BAD\n" : "PASS\n"); printf("END\n"); fflush(stdout); sleep(1); for (;;) pause(); }
static void put(const char *p, const char *t) { FILE *f = fopen(p, "w"); CHECK(f); fputs(t, f); CHECK(!fclose(f)); }
static int is(const char *p, const char *t) { char b[64] = ""; FILE *f = fopen(p, "r"); if (!f) return 0; b[fread(b, 1, 63, f)] = 0; fclose(f); return !strcmp(b, t); }
static int entries(const char *p) { int n = 0; DIR *d = opendir(p); if (!d) return -1; for (struct dirent *e; (e = readdir(d));) n += e->d_name[0] != '.'; closedir(d); return n; }
static long written(void) { long v[7]; FILE *f = fopen("/s/block/mmcblk0/stat", "r"); CHECK(f); for (int i = 0; i < 7; i++) CHECK(fscanf(f, "%ld", v + i) == 1); fclose(f); return v[6]; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void on(void) { CHECK(!mount("none", "/m", "overlay", 0, OPT)); }
static void off(void) { CHECK(!umount("/m")); }
int main(void) {
	const char *d[] = { "/d", "/s", "/l", "/u", "/m" };
	for (int i = 0; i < 5; i++) mkdir(d[i], 0755);
	mount("d", "/d", "devtmpfs", 0, 0); mount("s", "/s", "sysfs", 0, 0);
	int c = open("/d/console", O_RDWR); if (c >= 0) { dup2(c, 1); dup2(c, 2); }
	for (int i = 0; i < 100 && access("/d/mmcblk0", F_OK); i++) usleep(100000);
	CHECK(!mount("l", "/l", "tmpfs", 0, 0));
	put("/l/gone", "a"); put("/l/changed", "b"); put("/l/kept", "c"); mkdir("/l/dir", 0755); put("/l/dir/x", "d");
	CHECK(!mount("/d/mmcblk0", "/u", "ext4", 0, 0));
	mkdir("/u/up", 0755); mkdir("/u/wk", 0755);
	on(); off(); sync(); sync();
	for (int i = 0; i < 3; i++) { long w = written(); double t = now(); on(); t = now() - t; off(); sync(); printf("mount again: %.2f ms, %ld sectors written\n", t, written() - w); }
	struct stat st; CHECK(!stat("/u/wk/work", &st) && !(st.st_mode & 07777));
	on();
	CHECK(entries("/m") == 4); CHECK(!unlink("/m/gone")); put("/m/changed", "B"); put("/m/new", "n"); CHECK(!rename("/m/new", "/m/newer"));
	CHECK(!unlink("/m/dir/x")); CHECK(!rmdir("/m/dir")); CHECK(!mkdir("/m/dir", 0755)); CHECK(entries("/m/dir") == 0);
	off(); on();
	CHECK(access("/m/gone", F_OK) && is("/m/changed", "B") && is("/m/kept", "c") && is("/m/newer", "n") && entries("/m/dir") == 0 && entries("/m") == 4);
	CHECK(is("/l/changed", "b") && is("/l/gone", "a"));
	off();
	put("/u/wk/work/#1", "left"); mkdir("/u/wk/work/#2", 0755); put("/u/wk/work/#2/y", "left");
	on(); CHECK(entries("/u/wk/work") == 0); put("/m/kept", "C"); CHECK(is("/m/kept", "C")); off();
	CHECK(!chmod("/u/wk/work", 0755)); on(); CHECK(!stat("/u/wk/work", &st) && !(st.st_mode & 07777)); off();
	CHECK(!rmdir("/u/wk/work")); put("/u/wk/work", "file"); on(); CHECK(!stat("/u/wk/work", &st) && S_ISDIR(st.st_mode)); put("/m/last", "z"); off();
	CHECK(!umount("/u")); end(0);
}
