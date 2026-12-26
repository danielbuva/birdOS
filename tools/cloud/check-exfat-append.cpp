// SPDX-License-Identifier: GPL-2.0-or-later
// The guest of check-exfat-append.py: large DOS saves that grow in place, with dos-save.h itself.
// bird=FOLDERS,MODE,LAST. MODE 0 makes them, 1 saves once more, 2 opens them as a start does and says what they
// hold, 3 times a save of LAST MB and kills one at every quarter second. 4 fills folders to the end of their first
// piece, 5 puts more files in while another thread syncs.
#include <dirent.h>
#include <signal.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/wait.h>
#include <sched.h>
#include <unistd.h>
#define BIRD_DOS_BIG big
static unsigned big = 65536;
#define BIRD_DOS_ROOM 0u
#include "../system/dos-save.h"
#include <vector>

static void end(const char *why)
{
	if (why)
		printf("BIRD_FAIL %s: %s\n", why, strerror(errno));
	fflush(stdout);
	reboot(RB_POWER_OFF);
	for (;;)
		pause();
}

static void add(bird_dos_save &save, const char *name, size_t size, int seed)
{
	std::vector<unsigned char> data(size + 1);
	for (size_t i = 0; i < size; i++)
		data[i] = (unsigned char)(seed * 31 + i * 7 + i / 251);
	unsigned char local[30 + 16] = { 'P', 'K', 3, 4 };
	local[14] = (unsigned char)seed;   // stands in for the sum
	for (int i = 0; i < 4; i++)
		local[18 + i] = local[22 + i] = (unsigned char)(size >> 8 * i);
	local[26] = (unsigned char)strlen(name);
	memcpy(local + 30, name, strlen(name));
	save.Add(local, 30 + strlen(name), data.data(), (uint32_t)size, false);
}

static bool store(bird_dos_save &save, int version, size_t more = 70000)
{
	save.Begin();
	add(save, "A", 100000, 1);
	add(save, "B", 40000, 2 + version);
	if (version)
		add(save, "C", more, 10 + version);
	save.Commit();
	save.Wait();
	return !save.Failed();
}

static void file(const char *name, size_t size)
{
	std::vector<char> data(size, 'x');
	int fd = open(name, O_WRONLY | O_CREAT | O_EXCL, 0644);
	if (fd < 0 || write(fd, data.data(), size) != (ssize_t)size || fsync(fd) || close(fd))
		end(name);
}

static double now()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

static void slow(size_t more)
{
	big = 8 << 20;
	more <<= 20;
	mkdir("/card/slow", 0755);
	const char *path = "/card/slow/Game.pure.zip";
	{
		bird_dos_save save;
		save.Open(path);
		save.Begin();
		add(save, "BASE", 9 << 20, 1);
		save.Commit();
		save.Wait();
		uint64_t base = save.length;
		for (int beside = 0; beside < 2; beside++) {    // behind the old end, then a whole file
			big = beside ? 1u << 31 : 8 << 20;
			double from = now();
			save.Begin();
			add(save, "BASE", 9 << 20, 1);
			add(save, "MORE", more, 3 + beside);
			save.Commit();
			double given = now();
			save.Wait();
			printf("TIME %s %zu MB: the game waits %.2f s, the end %.2f s%s\n", beside ? "beside" : "behind", more >> 20, given - from, now() - given, save.Failed() ? " FAILED" : "");
		}
		(void)base;
	}
	for (int quarter = 0; quarter < 60; quarter += more > (10u << 20) ? 4 : 1) {
		big = 8 << 20;
		pid_t pid = fork();
		if (!pid) {
			bird_dos_save save;
			save.Open(path);
			save.Begin();
			add(save, "BASE", 9 << 20, 1);
			add(save, "MORE", more, 5 + quarter);
			save.Commit();
			save.Wait();
			_exit(save.Failed() ? 3 : 0);
		}
		int status = 0;
		for (int i = 0; i < quarter * 25 && !waitpid(pid, &status, WNOHANG); i++)
			usleep(10000);
		bool over = !kill(pid, 0) && waitpid(pid, &status, WNOHANG) == pid;
		if (!over) {
			kill(pid, SIGKILL);
			waitpid(pid, &status, 0);
		}
		bird_dos_save save;
		save.Open(path);
		int files = 0;
		DIR *d = opendir("/card/slow");
		while (readdir(d))
			files++;
		closedir(d);
		if (!save.length || files != 3)
			end("after a kill");
		if (WIFEXITED(status)) {
			printf("KILLS ok, up to %d quarters\n", quarter);
			return;
		}
	}
	end("never ended");
}

static void names(int folder, int from, int to)
{
	char path[96];
	for (int i = from; i < to; i++) {
		snprintf(path, sizeof path, "/card/many %d/Game %03d in a folder of many.sav", folder, i);
		int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0644);
		if (fd < 0 || close(fd))
			end(path);
	}
}

static void *syncs(void *)
{
	for (;;) {          // some other program does
		sync();
		usleep(2000);
	}
	return NULL;
}

int main()
{
	int folders = 0, mode = 0, last = 0;
	char line[512] = "", path[64];
	mkdir("/proc", 0755);
	mkdir("/dev", 0755);
	mkdir("/card", 0755);
	mount("proc", "/proc", "proc", 0, "");
	mount("devtmpfs", "/dev", "devtmpfs", 0, "");
	FILE *f = fopen("/proc/cmdline", "r");
	if (!f || !fgets(line, sizeof line, f) || sscanf(strstr(line, "bird="), "bird=%d,%d,%d", &folders, &mode, &last) != 3 ||
	    mount("/dev/vda", "/card", "exfat", 0, ""))
		end("start");
	if (mode == 3)
		slow(last);
	pthread_t other;
	if ((mode == 1 && last) || mode == 5)
		pthread_create(&other, NULL, syncs, NULL);
	for (int n = 0; n < folders && mode > 3; n++) {
		snprintf(path, sizeof path, "/card/many %d", n);
		if (mode == 4 && mkdir(path, 0755))
			end("folder");
		names(n, mode == 4 ? 0 : 200, mode == 4 ? 200 : 210);
		snprintf(path, sizeof path, "/card/Behind %d", n);
		if (mode == 4)
			file(path, 40000);
	}
	for (int n = 0; n < folders && mode < 3; n++) {
		snprintf(path, sizeof path, "/card/%d", n);
		if (mode == 0 && mkdir(path, 0755))
			end("folder");
		snprintf(path, sizeof path, "/card/%d/Game.pure.zip", n);
		bird_dos_save save;
		save.Open(path);
		if (mode == 0) {
			if (!store(save, 0))
				end("first");
			// Free blocks right behind it, or after one or two, or for all of it: then a foreign file.
			char gap[64];
			snprintf(gap, sizeof gap, "/card/%d/Gap", n);
			if (n % 4)
				file(gap, n % 4 * 32768);
			snprintf(path, sizeof path, "/card/%d/Other.gba", n);
			file(path, 100000);
			if (n % 4)
				unlink(gap);
		}
		if (mode == 1 && !store(save, 1))
			end("save");
		if (mode == 2)
			printf("FOLDER %d VERSION %d\n", n, save.length < 140000 ? -1 : save.length > 200000);
	}
	if ((mode != 1 || !last) && mode != 5)
		sync();
	umount("/card");
	end(NULL);
}
