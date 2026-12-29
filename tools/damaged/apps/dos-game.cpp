/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What DOSBox does with a game's ZIP of saves, around tools/system/dos-save.h:
 * it reads every file that the table and the file's own head still name, and writes them
 * all, with what the game changed. dos.c has the card and the cases. */
#define BIRD_DOS_BIG 20000u
#define BIRD_DOS_HELD 3000u
#define BIRD_DOS_PIECE 4096u
extern "C" unsigned dos_room;
unsigned dos_room;
#define BIRD_DOS_ROOM dos_room
#include "dos-save.h"
#include <map>
#include <sys/syscall.h>
#include <vector>

typedef std::vector<unsigned char> Bytes;
typedef std::map<std::string, Bytes> Files;

static uint32_t number(const unsigned char *p, int bytes)
{
	uint32_t n = 0;
	while (bytes--)
		n = n << 8 | p[bytes];
	return n;
}
static void put(unsigned char *to, uint32_t n, int bytes) { for (; bytes--; n >>= 8) *to++ = (unsigned char)n; }

static uint32_t sum(const unsigned char *data, size_t size)
{
	uint32_t c = ~0u;
	for (size_t i = 0; i < size; i++) {
		c ^= data[i];
		for (int bit = 0; bit < 8; bit++)
			c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0);
	}
	return ~c;
}

static Files files_in(const unsigned char *zip, size_t size)
{
	Files files;
	if (size < 22 || number(zip + size - 22, 4) != 0x06054b50)
		return files;
	size_t at = number(zip + size - 6, 4), end = at + number(zip + size - 10, 4);
	while (end <= size && at + 46 <= end && number(zip + at, 4) == 0x02014b50) {
		size_t name = number(zip + at + 28, 2), bytes = number(zip + at + 20, 4), local = number(zip + at + 42, 4);
		if (at + 46 + name > end)
			break;
		if (local + 30 <= size && number(zip + local, 4) == 0x04034b50) {
			size_t from = local + 30 + number(zip + local + 26, 2) + number(zip + local + 28, 2);
			if (from <= size && bytes <= size - from)
				files[std::string((const char *)zip + at + 46, name)] = Bytes(zip + from, zip + from + bytes);
		}
		at += 46 + name + number(zip + at + 30, 2) + number(zip + at + 32, 2);
	}
	return files;
}

static Bytes content(size_t size, unsigned seed)
{
	Bytes data(size);
	for (size_t i = 0; i < size; i++)
		data[i] = (unsigned char)(seed * 31 + i * 7 + i / 251);
	return data;
}

/* One start of the game: It writes one file, and all of them in its first. True: it is on the card. */
extern "C" int dos_plays(const char *path, unsigned changes, bool first, bool large)
{
	bird_dos_save saver;
	saver.Open(path);
	Bytes zip;
	/* Not through the card's calls: DOSBox reads for itself, and what it makes of a failure is its own. */
	int fd = (int)syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
	char piece[4096];
	for (ssize_t n; fd >= 0 && (n = syscall(SYS_read, fd, piece, sizeof(piece))) > 0;)
		zip.insert(zip.end(), piece, piece + n);
	if (fd >= 0)
		close(fd);
	Files files = files_in(zip.data(), zip.size());
	files["SAVE1.DAT"] = content(900 + changes % 100, changes);
	if (first)
		files["LEVEL.DAT"] = content(5000, 3);
	if (first && large)
		files["DATA"] = content(15000, 2);
	for (int tries = 0; tries < 2; tries++) {
		saver.Begin();
		for (Files::iterator f = files.begin(); f != files.end(); ++f) {
			unsigned char local[30 + 300] = { 'P', 'K', 3, 4 };
			size_t name = f->first.size() < 300 ? f->first.size() : 300;
			put(local + 12, 0x21, 2);
			put(local + 14, sum(f->second.data(), f->second.size()), 4);
			put(local + 18, (uint32_t)f->second.size(), 4);
			put(local + 22, (uint32_t)f->second.size(), 4);
			put(local + 26, (uint32_t)name, 2);
			memcpy(local + 30, f->first.data(), name);
			saver.Add(local, 30 + name, f->second.data(), (uint32_t)f->second.size(), false);
		}
		saver.Commit();
		saver.Wait();
		if (!saver.Failed())
			return 1;
	}
	return 0;
}

/* Has the ZIP `now` every file that `first` had, with the bytes that DOSBox got from
 * `damaged`? SAVE1.DAT is what the game wrote since. */
extern "C" int dos_holds(const void *now, size_t now_size, const void *first, size_t first_size, const void *damaged, size_t damaged_size)
{
	Files have = files_in((const unsigned char *)now, now_size), want = files_in((const unsigned char *)first, first_size),
	      got = files_in((const unsigned char *)damaged, damaged_size);
	for (Files::iterator f = want.begin(); f != want.end(); ++f)
		if (!have.count(f->first) || (f->first != "SAVE1.DAT" && got.count(f->first) && have[f->first] != got[f->first]))
			return 0;
	return 1;
}
