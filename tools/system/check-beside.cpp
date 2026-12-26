// SPDX-License-Identifier: GPL-2.0-or-later
// Saves with bird-beside.h, for test-beside.py.
// check FOLDER kill|full|fail N BYTES SEED   one save over Game.sav; at the Nth change to the
//   card it is killed, from then on the card is full, or that one call fails
// check FOLDER order                         many saves at once: each slot ends with its newest
#include "bird-beside.h"
#include <time.h>

static int step, at, slow;
static char how;
extern "C" {
ssize_t __real_write(int, const void *, size_t);
int __real_fsync(int);
int __real_rename(const char *, const char *);
int __real_unlink(const char *);
}
static bool stops(bool grows)
{
	int now = __atomic_add_fetch(&step, 1, __ATOMIC_RELAXED);
	if (how == 'k' && now == at)
		_exit(9);
	if (how == 'f' && grows && at && now >= at) {
		errno = ENOSPC;
		return true;
	}
	if (how == 'e' && now == at) {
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
extern "C" int __wrap_fsync(int fd) { usleep(slow); return stops(false) ? -1 : __real_fsync(fd); }
extern "C" int __wrap_rename(const char *a, const char *b) { return stops(false) ? -1 : __real_rename(a, b); }
extern "C" int __wrap_unlink(const char *a) { return stops(false) ? -1 : __real_unlink(a); }

static bool put(const char *name, unsigned size, unsigned seed)
{
	unsigned char data[8192];
	struct bird_beside *file = bird_beside_open(name);
	bool ok = file;
	for (unsigned n = 0; ok && n < size;) {
		unsigned part = 0;
		for (; part < sizeof(data) && n < size; part++, n++)
			data[part] = seed * 31 + n * 7 + n / 251;
		ok = bird_save_chunk(file->out, data, part);
	}
	if (file)
		bird_beside_close(file, ok);
	return ok;
}
static double now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

int main(int argc, char **argv)
{
	char name[600];
	if (argc == 3) {
		slow = 20000;       // a card that takes its time
		for (unsigned round = 0; round < 3; round++)
			for (unsigned slot = 0; slot < 4; slot++) {
				snprintf(name, sizeof(name), "%s/%u.sav", argv[1], slot);
				double from = now();
				if (!put(name, 5000, 10 * slot + round))
					return 1;
				if (!round && now() - from > 15)        // only a second save of the same slot waits
					return 2;
				if (!bird_beside_busy(name))
					return 3;
			}
		struct bird_beside *never = bird_beside_open(name);    // nor does one that nobody closes hold up the end
		bird_beside_wait(NULL);
		if (!never || bird_beside_state.started || bird_beside_failed())
			return 4;
		if (!put(name, 5000, 32))
			return 5;
		bird_beside_wait(NULL);
		return bird_beside_failed() ? 6 : 0;
	}
	how = argv[2][0] == 'k' ? 'k' : argv[2][1] == 'u' ? 'f' : 'e';
	at = atoi(argv[3]);
	snprintf(name, sizeof(name), "%s/Game.sav", argv[1]);
	bool ok = put(name, atoi(argv[4]), atoi(argv[5]));
	bird_beside_wait(name);
	bird_beside_wait(NULL);
	ok = !bird_beside_failed() && ok;
	fprintf(stderr, "%d\n", step);
	return ok ? 0 : 3;
}
