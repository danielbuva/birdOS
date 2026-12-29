/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A DOS game's saves are one ZIP with its table of contents at the end.
 * DOSBox Pure writes over it in place, so a full card, a kill or a power cut
 * in the middle left a file without a table: every save of that game gone.
 *
 * Here the old file stays whole until the new one is on the card, and a
 * thread of its own waits for the card, not the game.
 *
 * - Up to BIG bytes the whole file is written beside the old one, synced and
 *   renamed (bird-save.h).
 * - A larger one may hold an installed game, and copying it each time would take
 *   seconds. On a card that is nearly full there is no room for a second one. What changed and a new table go behind the old end, and nothing
 *   before that is touched. A small note says where the old end is until all is
 *   on the card. A cut or a full card goes back to that length. As long as that can't be
 *   done for sure, the note stays and nothing is written.
 * - What was replaced stays inside as unused bytes. Once they are more than the rest,
 *   the thread copies the file without them. The next save or the end of the game
 *   ends that copy, and the file stays as it was. It is synced piece by piece, so
 *   the end never waits for more than one.
 */
#include <pthread.h>
#include <string>
#include <unordered_map>
#include <sys/statvfs.h>
#define BIRD_SAVE_RAW
#include "bird-save.h"

#ifndef BIRD_DOS_BIG
#define BIRD_DOS_BIG (8u << 20)
#endif
#ifndef BIRD_DOS_ROOM
#define BIRD_DOS_ROOM (16u << 20)   /* with less room than this for a second file, nothing is copied */
#endif
#ifndef BIRD_DOS_HELD
#define BIRD_DOS_HELD (32u << 20)   /* more than this isn't kept in RAM a second time */
#endif

#ifndef BIRD_DOS_KEPT
#define BIRD_DOS_KEPT (32u << 20)   /* a larger one isn't copied because it is damaged: the end of the game would wait */
#endif

#ifndef BIRD_DOS_PIECE
#define BIRD_DOS_PIECE (4u << 20)
#endif

struct bird_dos_save
{
	enum { LOCAL = 30, ENTRY = 46, END = 22, KEEP = 16 };
	struct Note { char magic[8]; uint64_t length; unsigned char end[END]; };
	struct Entry { uint32_t offset, size; };
	typedef std::unordered_map<std::string, Entry> Table;   /* by local header, which holds name, date, size and sum */

	~bird_dos_save() { Wait(); }

	/* End what a cut left behind. Return the file count for the second reader. */
	uint32_t Open(const char *file)
	{
		path = file;
		size_t leaf = path.rfind('/');
		folder = leaf == std::string::npos ? std::string(".") : path.substr(0, leaf + 1);
		leaf = leaf == std::string::npos ? 0 : leaf + 1;
		uint32_t sum = 2166136261u;
		for (size_t i = leaf; i < path.size(); i++)
			sum = (sum ^ (unsigned char)path[i]) * 16777619u;
		char name[32];
		snprintf(name, sizeof(name), ".bird-save-%08x.end", sum);
		note = path.substr(0, leaf) + name;
		/* The game may have started without its saves then, so this session must not write over them. */
		closed = !GoBack();
		unread = false;
		if (!closed)
			Leftover(leaf);
		return Read();
	}

	/* The game reads through a separate stream. A file missing from that
	 * read is indistinguishable from one the player later removed. */
	void Incomplete() { unread = true; }

	bool Running()
	{
		if (!busy || pthread_mutex_trylock(&lock))
			return busy;
		bool over = done;
		pthread_mutex_unlock(&lock);
		if (over)
			Wait();
		return !over;
	}

	/* A copy without the unused bytes can be made at any time, so nobody waits for it. */
	void Hurry() { __atomic_store_n(&hurry, true, __ATOMIC_RELAXED); }

	void Wait()
	{
		if (!busy)
			return;
		Hurry();
		pthread_join(thread, NULL);
		busy = false;
	}

	/* Did the last one reach the card? Says no once. */
	bool Failed() { bool was = failed; failed = false; return was; }

	void Begin()
	{
		Wait();
		fresh.clear();
		body.clear();
		table.clear();
		count = 0;
		changed = broken = false;
		append = length && (length > BIRD_DOS_BIG || Free() < length + BIRD_DOS_ROOM);
		start = append ? length : 0;
		out = NULL;
		fd = -1;
	}

	void Add(const unsigned char *local, size_t local_size, const unsigned char *data, uint32_t size, bool folder_entry)
	{
		std::string key((const char *)local, local_size);
		Table::iterator old = entries.find(key);
		uint64_t offset = start + body.size();
		if (old == entries.end())
			changed = true;
		if (append && old != entries.end())
			offset = old->second.offset;
		else {
			body.append(key);
			if (size)
				body.append((const char *)data, size);
		}
		/* A ZIP counts to 4 GB. */
		if (start + body.size() > 0xFFFFFFFFu - (64u << 20) || count == 0xFFFF)
			broken = true;
		Entry entry = { (uint32_t)offset, size };
		fresh[key] = entry;
		Row(table, key, entry.offset, folder_entry);
		count++;
		if (body.size() > BIRD_DOS_HELD)
			broken = !(Target() && Put()) || broken;
	}

	/* The rest is the thread's. Without one it is done here. */
	void Commit()
	{
		if (!changed && !unsynced && length && count == entries.size() && !out && fd < 0)
			return;
		done = false;
		hurry = false;
		busy = !pthread_create(&thread, NULL, Work, this);
		if (!busy)
			Work(this);
	}

	uint64_t length = 0;    /* of the file on the card, 0 without a whole one */

private:
	std::string path, folder, note, body, table;
	Table entries, fresh;
	uint64_t start = 0;
	uint32_t count = 0, kept = 0;    /* bytes before the first change to a damaged ZIP */
	struct bird_save *out = NULL;
	int fd = -1;
	bool append = false, changed = false, broken = false, busy = false, done = false, failed = false, hurry = false;
	bool closed = false, unsynced = false, unread = false;
	bool torn = false, looked = false;      /* the table is not all there; its files were looked at */
	pthread_t thread;
	pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

	static uint32_t Get(const void *from, int bytes)
	{
		const unsigned char *p = (const unsigned char *)from;
		uint32_t n = 0;
		while (bytes--)
			n = n << 8 | p[bytes];
		return n;
	}
	static void Set(unsigned char *to, uint32_t n, int bytes)
	{
		for (; bytes--; n >>= 8)
			*to++ = (unsigned char)n;
	}
	static void Row(std::string &to, const std::string &local, uint32_t offset, bool folder_entry)
	{
		unsigned char row[ENTRY] = { 'P', 'K', 1, 2 };
		memcpy(row + 6, local.data() + 4, 26);
		Set(row + 38, folder_entry ? 0x10 : 0, 4);
		Set(row + 42, offset, 4);
		to.append((const char *)row, sizeof(row));
		to.append(local, LOCAL, std::string::npos);
	}
	static void End(std::string &to, uint32_t rows, uint32_t size, uint32_t at)
	{
		unsigned char end[END] = { 'P', 'K', 5, 6 };
		Set(end + 8, rows, 2);
		Set(end + 10, rows, 2);
		Set(end + 12, size, 4);
		Set(end + 16, at, 4);
		to.append((const char *)end, sizeof(end));
	}
	/* Like an old table, these bytes are between members and the new table.
	 * They name no file. Even an empty ZIP can keep its earlier contents. */
	void Keep(std::string &to)
	{
		if (kept) {
			unsigned char mark[KEEP] = { 'B', 'I', 'R', 'D', 'K', 'E', 'E', 'P' };
			Set(mark + 8, kept, 4);
			Set(mark + 12, ~kept, 4);
			to.append((const char *)mark, KEEP);
		}
	}
	static bool Read(int from, void *to, size_t size, uint64_t at)
	{
		char *p = (char *)to;
		while (size) {
			ssize_t n = pread(from, p, size, at);
			if (n < 0 && errno == EINTR)
				continue;
			if (n <= 0)
				return false;
			p += n;
			at += n;
			size -= n;
		}
		return true;
	}
	/* `save`: it may take the room that is held for saves (bird-save.h). */
	static bool Write(int to, const void *data, size_t size, bool save = true)
	{
		const char *p = (const char *)data;
		while (size) {
			ssize_t n = write(to, p, size);
			if (n < 0 && errno == EINTR)
				continue;
			if (n < 0 && errno == ENOSPC && save && bird_save_room(to)) {
				save = false;
				continue;
			}
			if (n <= 0)
				return false;
			p += n;
			size -= n;
		}
		return true;
	}

	/* Does a table of contents end this file, and only this? */
	static bool Whole(int from, uint64_t *size, unsigned char end[END])
	{
		struct stat st;
		if (fstat(from, &st) || !S_ISREG(st.st_mode) || st.st_size < END ||
		    !Read(from, end, END, st.st_size - END) || Get(end, 4) != 0x06054b50 ||
		    (uint64_t)Get(end + 12, 4) + Get(end + 16, 4) + END != (uint64_t)st.st_size)
			return false;
		*size = st.st_size;
		return true;
	}

	/* The cut came while something was written behind the old end. False: it is not
	 * known what lies there, so the note stays and nobody may write to the file. */
	bool GoBack()
	{
		Note old;
		unsigned char end[END];
		struct stat st;
		int from = open(note.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
		if (from < 0)
			return bird_absent(note.c_str());
		bool known = !fstat(from, &st), torn = known && st.st_size < (off_t)sizeof(old);
		if (known && !torn)
			known = Read(from, &old, sizeof(old), 0);
		close(from);
		if (!known)
			return false;
		/* A cut while the note was written: nothing is behind the old end yet. */
		if (torn || memcmp(old.magic, "BIRDDOS1", 8) || old.length < END)
			return Forget();
		from = open(path.c_str(), O_RDWR | O_CLOEXEC);
		if (from < 0)
			return bird_absent(path.c_str()) && Forget();
		/* An older birdOS may have written the file since. Then the old end isn't there any more. */
		bool over = !fstat(from, &st);
		if (over && (uint64_t)st.st_size > old.length) {
			over = Read(from, end, END, old.length - END);
			if (over && !memcmp(end, old.end, END))
				over = !ftruncate(from, old.length) && !fsync(from);
		}
		close(from);
		return over && Forget();
	}

	/* A note that stayed would take away what is saved later. */
	bool Forget() { return !unlink(note.c_str()) || errno == ENOENT; }

	bool SyncFolder()
	{
		int dir = open(folder.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
		return dir >= 0 && bird_save_sync(dir);
	}

	/* A first save has no older one to fall back to, so a whole new file is used. */
	void Leftover(size_t leaf)
	{
		std::string left = path.substr(0, leaf) + ".bird-save-XXXXXX";
		uint64_t size;
		struct stat st;
		unsigned char end[END];
		bird_save_letters(path.c_str(), &left[left.size() - 6]);
		int from = open(left.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
		if (from < 0)
			return;
		bool there = !lstat(path.c_str(), &st);
		bool torn = there;
		if (!there && bird_absent(path.c_str())) {
			errno = 0;
			if (Whole(from, &size, end))
				(void)!(fsync(from) || rename(left.c_str(), path.c_str()));
			else
				torn = !errno;  /* read, and no end is there */
		}
		close(from);
		if (torn)
			unlink(left.c_str());
	}

	/* What the file on the card holds, from its table. */
	uint32_t Read()
	{
		unsigned char end[END];
		uint64_t size = 0;
		uint32_t count = 0;
		size_t at = 0;
		entries.clear();
		length = 0;
		kept = 0;
		uint32_t files = 0;    /* the game also makes directories from paths */
		looked = false;
		torn = false;
		int from = open(path.c_str(), O_RDONLY | O_CLOEXEC);
		if (from >= 0 && Whole(from, &size, end)) {
			uint32_t offset = Get(end + 16, 4);
			at = offset >= KEEP ? KEEP : 0;
			std::string rows(at + Get(end + 12, 4), 0);
			if (rows.empty() || Read(from, &rows[0], rows.size(), offset - at)) {
				length = size;
				if (at && !memcmp(rows.data(), "BIRDKEEP", 8)) {
					uint32_t n = Get(rows.data() + 8, 4);
					if (n && n == ~Get(rows.data() + 12, 4) && n <= offset - at)
						kept = n;
					else
						torn = true;
				}
			}
			for (; length && at + ENTRY <= rows.size(); count++) {
				const char *row = &rows[at];
				size_t name = Get(row + 28, 2), more = Get(row + 30, 2) + Get(row + 32, 2);
				if (Get(row, 4) != 0x02014b50 || at + ENTRY + name + more > rows.size())
					break;
				if (name && row[ENTRY + name - 1] != '/')
					files++;
				/* Only as this writes them. Any other is written again. */
				if (!more && !Get(row + 10, 2)) {
					std::string local("PK\3\4", 4);
					local.append(row + 6, 26);
					local.append(row + ENTRY, name);
					Entry entry = { Get(row + 42, 4), Get(row + 20, 4) };
					entries[local] = entry;
				}
				else
					torn = true;    /* or somebody else's ZIP, which stays once as well */
				at += ENTRY + name + more;
			}
			torn = length && (torn || at != rows.size() || count != Get(end + 10, 2));
		}
		if (from >= 0)
			close(from);
		return files;
	}

	/* A file without a table, as builds up to 22 could leave it. Nothing here can
	 * read it, but a repair tool could. */
	bool Aside()
	{
		struct stat st;
		if (stat(path.c_str(), &st))
			return bird_absent(path.c_str());
		if (!st.st_size)
			return true;
		for (int i = 1; i < 100; i++) {
			std::string to = path + ".bird-" + std::to_string(i);
			if (bird_absent(to.c_str()))
				return bird_save_copy(path.c_str(), to.c_str(), NULL);
			if (bird_save_same(path.c_str(), to.c_str()))
				return SyncFolder();    /* a run cut after the rename */
		}
		return false;
	}

	/* Before the first change, check the local headers DOSBox needs to load each file.
	 * Keep a damaged ZIP beside the new one. When the ZIP is very large or the card
	 * is nearly full, later saves and even Tidy() keep the old bytes at the front. */
	bool Looked()
	{
		if ((looked && (!kept || append)) || !length)
			return true;
		torn |= unread;
		int from = open(path.c_str(), O_RDONLY | O_CLOEXEC);
		std::string local;
		for (Table::iterator e = entries.begin(); from >= 0 && !torn && e != entries.end(); ++e) {
			uint64_t at = e->second.offset, size = e->first.size();
			local.resize(size);
			if (at + size + e->second.size > length)
				torn = true;
			else if (!Read(from, &local[0], size, at)) {
				close(from);
				from = -1;
			}
			else
				torn = local != e->first;
		}
		if (from < 0)
			return false;
		close(from);
		if (torn || kept) {
			if (append && (length > BIRD_DOS_KEPT || Free() < length + BIRD_DOS_ROOM)) {
				if (torn)
					kept = (uint32_t)length;
			}
			else {
				if (!Aside())
					return false;
				kept = 0;
			}
		}
		return looked = true;
	}

	bool Target()
	{
		if (closed || length > 0xFFFFFFFFu || !Looked())
			return false;
		if (!append)
			return out || ((length || Aside()) && Start());
		if (fd >= 0)
			return true;
		Note old = {};
		uint64_t size;
		if (!GoBack())  /* what a failure left */
			return false;
		if ((fd = open(path.c_str(), O_RDWR | O_CLOEXEC)) < 0)
			return false;
		memcpy(old.magic, "BIRDDOS1", 8);
		old.length = length;
		int to = -1;
		/* Not over a file that somebody else has changed. */
		bool ok = Whole(fd, &size, old.end) && size == length &&
			(to = open(note.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644)) >= 0 &&
			Write(to, &old, sizeof(old)) && !fsync(to);
		if (to >= 0 && close(to))
			ok = false;
		if (ok && SyncFolder() && lseek(fd, length, SEEK_SET) == (off_t)length)
			return true;
		close(fd);
		fd = -1;
		unlink(note.c_str());
		return false;
	}

	bool Start()
	{
		out = bird_save_begin(path.c_str(), false);
		return out && bird_save_one_stage(out);
	}

	bool Put()
	{
		bool ok = Write(append ? fd : out->fd, body.data(), body.size());
		start += body.size();
		body.clear();
		return ok;
	}

	static void *Work(void *self)
	{
		bird_dos_save *s = (bird_dos_save *)self;
		s->failed = !s->Save();
		std::string().swap(s->body);
		if (!s->failed && s->length > BIRD_DOS_BIG)
			s->Tidy();
		pthread_mutex_lock(&s->lock);
		s->done = true;
		pthread_mutex_unlock(&s->lock);
		return NULL;
	}

	bool Save()
	{
		if (unsynced && !changed && !broken && count == entries.size() && !out && fd < 0)
			return !(unsynced = !SyncFolder());
		bool ok = !broken && Target();
		if (ok && start + body.size() + table.size() + END + (kept ? KEEP : 0) > 0xFFFFFFFFu)
			ok = false;
		if (ok) {
			Keep(body);
			uint32_t at = (uint32_t)(start + body.size());
			body += table;
			End(body, count, (uint32_t)table.size(), at);
			ok = Put();
		}
		uint64_t size = start;  /* Put() counted the complete file. */
		if (!append)
			ok = out && bird_save_end(out, ok, NULL);
		else if (fd >= 0) {
			/* The note goes for good, or the next start would go back to the older saves. */
			ok = ok && !fsync(fd) && Forget();
			close(fd);
			if (ok)
				ok = SyncFolder();
			else
				GoBack();       /* if that fails too, the next save or start does it */
		}
		out = NULL;
		fd = -1;
		if (ok) {
			entries.swap(fresh);
			length = size;
			unread = false;
		}
		else if (!closed)
			Read();         /* the file may be the old one or the new one */
		unsynced = !ok;
		return ok;
	}

	uint64_t Free()
	{
		struct statvfs room;
		return statvfs(folder.c_str(), &room) ? 0 : (uint64_t)room.f_bavail * room.f_frsize;
	}

	/* The file without what no longer counts. */
	void Tidy()
	{
		uint64_t live = kept, at = kept;
		for (Table::iterator e = entries.begin(); e != entries.end(); ++e)
			if (e->second.offset >= kept)
				live += e->first.size() + e->second.size;
		if (torn || length < 2 * live + BIRD_DOS_BIG || Free() < live + BIRD_DOS_ROOM)
			return;
		int from = open(path.c_str(), O_RDONLY | O_CLOEXEC);
		struct bird_save *to = from >= 0 ? bird_save_begin(path.c_str(), false) : NULL;
		bool ok = to && bird_save_one_stage(to);
		Table moved;
		std::string rows, piece;
		uint32_t loose = 0;
		auto copy = [&](uint64_t where, uint64_t left, const std::string *key) {
			for (bool first = true; ok && left; first = false) {
				piece.resize(left < 65536 ? left : 65536);
				ok = !__atomic_load_n(&hurry, __ATOMIC_RELAXED) && Read(from, &piece[0], piece.size(), where) &&
					(!first || !key || !piece.compare(0, key->size(), *key)) && Write(to->fd, piece.data(), piece.size(), false);
				if ((loose += piece.size()) >= BIRD_DOS_PIECE) {
					ok = ok && !fsync(to->fd);
					loose = 0;
				}
				left -= piece.size();
				where += piece.size();
			}
		};
		copy(0, kept, NULL);
		for (Table::iterator e = entries.begin(); ok && e != entries.end(); ++e) {
			Entry entry = e->second;
			uint64_t bytes = e->first.size() + entry.size;
			if (entry.offset >= kept) {
				copy(entry.offset, bytes, &e->first);
				entry.offset = (uint32_t)at;
				at += bytes;
			}
			else if (entry.offset + bytes > kept)
				ok = false;
			moved[e->first] = entry;
			Row(rows, e->first, entry.offset, e->first[e->first.size() - 1] == '/');
		}
		if (kept) {
			piece.clear();
			Keep(piece);
			ok = ok && Write(to->fd, piece.data(), piece.size(), false);
			at += KEEP;
		}
		End(rows, (uint32_t)entries.size(), (uint32_t)rows.size(), (uint32_t)at);
		ok = ok && Write(to->fd, rows.data(), rows.size(), false);
		if (to && bird_save_end(to, ok, NULL)) {
			entries.swap(moved);
			length = at + rows.size();
		}
		if (from >= 0)
			close(from);
	}
};
