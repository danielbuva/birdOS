// SPDX-License-Identifier: GPL-2.0-or-later
// Writes one round of a DOS game's saves with dos-save.h, for test-dos-save.py.
// check FILE open|kill|full|fail|read|lost N NAME=SIZE:SEED...  At the Nth change to the card it is killed,
// from then on the card is full, or that one call fails. read, lost: the Nth opening or reading fails, or all
// from there. N 0: nothing happens. With HELD in the environment that file holds room on the card, and once it
// has gone the card isn't full any more.
#define BIRD_DOS_BIG 20000u
#define BIRD_DOS_KEPT 30000u
#define BIRD_DOS_HELD 3000u
#define BIRD_DOS_PIECE 4096u
static unsigned long long room;
#define BIRD_DOS_ROOM room
static const char *held_file = "/nowhere/held", *given_file = "/nowhere/given";
#define BIRD_SAVE_ROOM held_file
#define BIRD_SAVE_GIVEN given_file
#include "dos-save.h"
#include <vector>
#include <sys/types.h>

static int step, at;
static char how;
extern "C" {
ssize_t __real_write(int, const void *, size_t);
int __real_fsync(int);
int __real_rename(const char *, const char *);
int __real_ftruncate(int, off_t);
int __real_unlink(const char *);
int __real_open(const char *, int, ...);
ssize_t __real_pread(int, void *, size_t, off_t);
}
static int looks;
static bool blind()
{
	looks++;
	if ((how == 'r' && looks == at) || (how == 'l' && at && looks >= at)) {
		errno = EIO;
		return true;
	}
	return false;
}
extern "C" int __wrap_open(const char *name, int flags, ...)
{
	return blind() ? -1 : __real_open(name, flags, 0644);
}
extern "C" ssize_t __wrap_pread(int fd, void *p, size_t n, off_t from) { return blind() ? -1 : __real_pread(fd, p, n, from); }
static bool stops(bool grows)
{
	step++;
	if (how == 'k' && step == at)
		_exit(9);
	if (how == 'f' && grows && at && step >= at && !(getenv("HELD") && access(held_file, F_OK))) {
		errno = ENOSPC;
		return true;
	}
	if (how == 'e' && step == at) {
		errno = EIO;
		return true;
	}
	return false;
}
extern "C" ssize_t __wrap_write(int fd, const void *p, size_t n)
{
	if (how == 'k' && step + 1 == at && n > 1)
		(void)!__real_write(fd, p, n / 2);     // half of it
	return stops(true) ? -1 : __real_write(fd, p, n);
}
extern "C" int __wrap_fsync(int fd) { return stops(false) ? -1 : __real_fsync(fd); }
extern "C" int __wrap_rename(const char *a, const char *b) { return stops(false) ? -1 : __real_rename(a, b); }
extern "C" int __wrap_ftruncate(int fd, off_t n) { return stops(false) ? -1 : __real_ftruncate(fd, n); }
extern "C" int __wrap_unlink(const char *a) { return stops(false) ? -1 : __real_unlink(a); }

static void put(unsigned char *to, uint32_t n, int bytes) { for (; bytes--; n >>= 8) *to++ = n; }
static uint32_t sum(const std::vector<unsigned char> &data)
{
	uint32_t c = ~0u;
	for (unsigned char b : data) {
		c ^= b;
		for (int i = 0; i < 8; i++)
			c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0);
	}
	return ~c;
}

int main(int argc, char **argv)
{
	bird_dos_save save;
	room = getenv("NO_ROOM") ? 1ull << 60 : 0;
	if (getenv("HELD"))
		held_file = getenv("HELD");
	how = strchr("krl", argv[2][0]) ? argv[2][0] : argv[2][1] == 'u' ? 'f' : 'e';
	at = atoi(argv[3]);
	uint32_t files = save.Open(argv[1]);
	if (const char *seen = getenv("DOS_SEEN"))
		if ((uint32_t)atoi(seen) != files || getenv("DOS_READ_FAILED"))
			save.Incomplete();
	if (argv[2][0] == 'o')     // as a start does
		return 0;
	int opened = looks, all = 0;
again:
	save.Begin();
	for (int i = 4; i < argc; i++) {
		char name[80];
		unsigned size, seed;
		if (sscanf(argv[i], "%79[^=]=%u:%u", name, &size, &seed) != 3)
			return 2;
		std::vector<unsigned char> data(size);
		for (unsigned n = 0; n < size; n++)
			data[n] = seed * 31 + n * 7 + n / 251;
		unsigned char local[30 + 80] = { 'P', 'K', 3, 4 };
		put(local + 12, 0x21, 2);
		put(local + 14, sum(data), 4);
		put(local + 18, size, 4);
		put(local + 22, size, 4);
		put(local + 26, strlen(name), 2);
		memcpy(local + 30, name, strlen(name));
		save.Add(local, 30 + strlen(name), data.data(), size, name[strlen(name) - 1] == '/');
	}
	save.Commit();
	while (save.Running())
		usleep(200);
	bool failed = save.Failed();
	if (failed && at && getenv("AGAIN")) {     // as the emulator does after five seconds
		all = step;
		at = 0;
		goto again;
	}
	fprintf(stderr, "%d %d %d\n", all ? all : step, looks, opened);
	return failed ? 3 : 0;
}
