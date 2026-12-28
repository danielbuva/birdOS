// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Files on BIRD, the card's first partition: FAT32 with 512-byte sectors, as
 * birdOS makes it. Read only. Anything else about the card is ODD.
 */
#include "boot.h"

#ifndef FIRST
#define FIRST		32768u		/* the one place BIRD ever starts */
#endif
#define END		0x0ffffff8u

static struct { u32 first, fat, fat_sectors, data, cluster, root, clusters; } fs;

/* Directories and the FAT, eight sectors at a time. */
#define KEPT 16
#define KEEP 8
#define NEAR 4			/* of those eight: 16 KB more cost less than another command */
static u8 kept[KEPT][KEEP * SECTOR] NOINIT;
static u32 kept_at[KEPT], kept_next;

static u32 le16(const u8 *p) { return p[0] | p[1] << 8; }
static u32 le32(const u8 *p) { return le16(p) | le16(p + 2) << 16; }

static int sector(u32 at, const u8 **data)
{
	u32 from = at & ~(KEEP - 1u), i;
	int err;

	for (i = 0; i < KEPT; i++)
		if (kept_at[i] == from + 1)
			goto found;
	i = kept_next++ % KEPT;
	kept_at[i] = 0;
	err = card_read(from, (u64)kept[i], KEEP, NULL);
	if (err)
		return err;
	kept_at[i] = from + 1;
found:
	*data = kept[i] + (at - from) * SECTOR;
	return OK;
}

static int layout(u32 first)
{
	const u8 *s;
	u32 reserved, total;
	int err;

	err = sector(first, &s);
	if (err)
		return err;
	reserved = le16(s + 14);
	total = le32(s + 32);
	fs.cluster = s[13];
	fs.fat_sectors = le32(s + 36);
	fs.root = le32(s + 44);
	if (le16(s + 510) != 0xaa55 || memcmp(s + 82, "FAT32   ", 8) || le16(s + 11) != SECTOR ||
	    !fs.cluster || fs.cluster & (fs.cluster - 1) || !reserved || !s[16] || s[16] > 2 ||
	    le16(s + 17) || le16(s + 19) || le16(s + 22) || !fs.fat_sectors ||
	    fs.fat_sectors > 0x200000 || total > 0x80000000u ||
	    total <= reserved + s[16] * fs.fat_sectors)
		return ODD;
	fs.fat = first + reserved;
	fs.first = first;
	fs.data = fs.fat + s[16] * fs.fat_sectors;
	fs.clusters = (total - reserved - s[16] * fs.fat_sectors) / fs.cluster;
	if ((fs.clusters + 2 + 127) / 128 > fs.fat_sectors)
		return ODD;
	return OK;
}

int files_open(void)
{
	memset(kept_at, 0, sizeof(kept_at));
	return layout(FIRST);
}

void files_give(struct start_told *told)
{
	told->kept = (u64)kept;
	told->kept_at = (u64)kept_at;
	told->kept_count = KEPT;
	told->kept_sectors = KEEP;
	told->first = fs.first;
}

/* The other part may keep more, less or other pieces than this one. */
int files_take(const struct start_told *told)
{
	const u32 *at = (const u32 *)told->kept_at;
	u32 i;

	if (told->kept == (u64)kept)
		return OK;		/* it is the same program */
	memset(kept_at, 0, sizeof(kept_at));
	kept_next = 0;
	for (i = 0; told->kept_sectors == KEEP && i < told->kept_count && kept_next < KEPT; i++) {
		if (!at[i])
			continue;
		memcpy(kept[kept_next], (const u8 *)told->kept + i * KEEP * SECTOR, KEEP * SECTOR);
		kept_at[kept_next++] = at[i];
	}
	kept_next %= KEPT;
	return layout(told->first);
}

static int real(u32 cluster)
{
	return cluster >= 2 && cluster - 2 < fs.clusters;
}

static u32 place(u32 cluster)
{
	return fs.data + (cluster - 2) * fs.cluster;
}

static int following(u32 *cluster)
{
	const u8 *s;
	int err = sector(fs.fat + *cluster / 128, &s);

	if (err)
		return err;
	*cluster = le32(s + *cluster % 128 * 4) & 0x0fffffff;
	return *cluster >= END || real(*cluster) ? OK : ODD;
}

static u8 lower(u8 c)
{
	return c >= 'A' && c <= 'Z' ? c + 32 : c;
}

/* The name an entry gives, long or short. Long parts come first, last part first. */
struct name { u8 text[256]; u32 length; u8 sum, next; };

static void long_part(struct name *name, const u8 *e)
{
	static const u8 at[13] = { 1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30 };
	u32 order = e[0] & 0x1f, i;

	if (e[0] & 0x40) {
		name->length = 0;
		name->sum = e[13];
		name->next = order;
	}
	if (!order || order > 19 || order != name->next || e[13] != name->sum) {
		name->next = 0xff;
		return;
	}
	name->next--;
	for (i = 0; i < 13; i++) {
		u32 c = le16(e + at[i]), pos = (order - 1) * 13 + i;

		if (c == 0xffff)
			continue;
		if (!c) {
			name->length = pos;
			continue;
		}
		if (pos > 254 || c > 0x7e) {
			name->next = 0xff;
			return;
		}
		name->text[pos] = c;
		if (e[0] & 0x40 && name->length <= pos)
			name->length = pos + 1;
	}
}

static int is(struct name *name, const u8 *e, const char *want, u32 length)
{
	u8 sum = 0, text[12];
	u32 i, n = 0;

	for (i = 0; i < 11; i++)
		sum = (sum >> 1 | sum << 7) + e[i];
	if (!name->next && name->sum == sum && name->length == length) {
		for (i = 0; i < length && lower(name->text[i]) == lower(want[i]); i++)
			;
		if (i == length)
			return 1;
	}
	for (i = 0; i < 8 && e[i] != ' '; i++)
		text[n++] = e[i];
	if (e[8] != ' ')
		text[n++] = '.';
	for (i = 8; i < 11 && e[i] != ' '; i++)
		text[n++] = e[i];
	if (n != length)
		return 0;
	for (i = 0; i < n && lower(text[i]) == lower(want[i]); i++)
		;
	return i == n;
}

/* The entry of one name in the directory that starts at *cluster. */
static int look(u32 *cluster, const char *want, u32 length, int directory, u32 *bytes)
{
	struct name name = { .next = 0xff };
	u32 at = *cluster, walked, i, k;

	/* The specification ends a directory at 2 MiB. */
	for (walked = 0; at < END && walked <= 0x200000 / SECTOR; walked += fs.cluster) {
		int err;

		for (i = 0; i < fs.cluster; i++) {
			const u8 *s;

			err = sector(place(at) + i, &s);
			if (err)
				return err;
			for (k = 0; k < SECTOR; k += 32) {
				const u8 *e = s + k;

				if (!e[0])
					return ODD;
				if (e[0] == 0xe5) {
					name.next = 0xff;
				} else if ((e[11] & 0x3f) == 0x0f) {
					long_part(&name, e);
				} else {
					if (!(e[11] & 0x08) && is(&name, e, want, length)) {
						if (!(e[11] & 0x10) == !!directory)
							return ODD;
						*cluster = le16(e + 20) << 16 | le16(e + 26);
						*bytes = le32(e + 28);
						return real(*cluster) ? OK : ODD;
					}
					name.next = 0xff;
				}
			}
		}
		err = following(&at);
		if (err)
			return err;
	}
	return ODD;
}

int file_find(const char *path, struct file *file)
{
	u32 cluster = fs.root, left, bytes = 0;
	int err;

	if (!real(cluster))
		return ODD;
	while (*path == '/') {
		u32 length;

		for (path++, length = 0; path[length] && path[length] != '/'; length++)
			;
		if (!length)
			return ODD;
		err = look(&cluster, path, length, path[length] == '/', &bytes);
		if (err)
			return err;
		path += length;
	}
	if (*path || !bytes)
		return ODD;
	file->bytes = bytes;
	file->extents = 0;
	for (left = (bytes + SECTOR - 1) / SECTOR; left;) {
		struct extent *last = file->extents ? &file->at[file->extents - 1] : NULL;
		u32 n = left < fs.cluster ? left : fs.cluster;

		if (last && last->sector + last->sectors == place(cluster)) {
			last->sectors += n;
		} else {
			if (file->extents == EXTENTS)
				return ODD;
			file->at[file->extents++] = (struct extent){ place(cluster), n };
		}
		left -= n;
		if (!left)
			break;
		err = following(&cluster);
		if (err)
			return err;
		if (cluster >= END)
			return ODD;
	}
	/* A chain that runs on belongs to a longer file than the entry says. */
	err = following(&cluster);
	return err ? err : cluster >= END ? OK : ODD;
}

/* arrived() counts from the start of the file. */
static arrived_fn *tell;
static u64 before;

static void part(u64 bytes, u64 to_come)
{
	tell(before + bytes, to_come);
}

static inline __attribute__((always_inline)) int read_rest(const struct file *file, u64 to, u32 there, arrived_fn *arrived)
{
	u32 i, skip = there / SECTOR;
	int err;

	tell = arrived;
	before = there;
	for (i = 0; i < file->extents; i++) {
		u32 sectors = file->at[i].sectors;

		if (skip >= sectors) {
			skip -= sectors;
			continue;
		}
		err = card_read(file->at[i].sector + skip, to + before, sectors - skip,
				arrived ? part : NULL);
		if (err)
			return err;
		before += (sectors - skip) * SECTOR;
		skip = 0;
	}
	return OK;
}

int file_read(const struct file *file, u64 to, arrived_fn *arrived)
{
	return read_rest(file, to, 0, arrived);
}

int file_read_rest(const struct file *file, u64 to, u32 there, arrived_fn *arrived)
{
	return read_rest(file, to, there, arrived);
}

/* Where a file's chain lies in the FAT if the file is in one piece, first and last, by eight sectors. What is kept already is left out. */
static int chain_of(const char *path, u32 *from, u32 *to)
{
	u32 cluster = fs.root, bytes = 0, n;
	int err;

	while (*path == '/') {
		for (path++, n = 0; path[n] && path[n] != '/'; n++)
			;
		if ((err = look(&cluster, path, n, path[n] == '/', &bytes)))
			return err;
		path += n;
	}
	if (!bytes)
		return ODD;
	*from = (fs.fat + cluster / 128) / KEEP;
	*to = (fs.fat + (cluster + (bytes - 1) / SECTOR / fs.cluster) / 128) / KEEP;
	for (n = 0; n < KEPT; n++)		/* the file before this one brought it */
		if (kept_at[n] == *from * KEEP + 1) {
			++*from;
			n = ~0u;
		}
	n = (fs.fat + fs.fat_sectors - 1) / KEEP;	/* of a damaged length */
	if (*to > n)
		*to = n;
	return OK;
}

/*
 * With clusters of 1 KiB a kernel's chain is 40 sectors of the FAT, and every
 * command costs more than its eight sectors do. So the sectors that a file in one piece
 * needs come at once, before file_find(), which decides. Of any other file it reads some for nothing.
 * A build's files lie behind each other, and so do their chains: then one command brings both.
 */
int files_ahead(const char *path, const char *other)
{
	u32 from, to, from2, to2, n;
	int err;

	if ((err = chain_of(path, &from, &to)))
		return err;
	if (other) {
		if ((err = chain_of(other, &from2, &to2)))
			return err;
		if (from <= to && from2 <= to2 && from2 <= to + NEAR && from <= to2 + NEAR) {
			from = from < from2 ? from : from2;
			to = to > to2 ? to : to2;
		} else if ((err = files_ahead(other, NULL))) {
			return err;
		}
	}
	/* file_find() brings a single one as fast. */
	if (from >= to || kept_next >= KEPT)
		return OK;
	n = to - from + 1;
	if (n > KEPT - kept_next)
		n = KEPT - kept_next;
	if ((err = card_read(from * KEEP, (u64)kept[kept_next], n * KEEP, NULL)))
		return err;
	while (n--)
		kept_at[kept_next++] = from++ * KEEP + 1;
	return OK;
}
