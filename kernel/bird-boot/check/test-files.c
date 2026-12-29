// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * files.c and choice.c on the host, on cards that mkfs.vfat and mtools made.
 *
 *     test-files CARD PATH COPY     the file on the card is byte for byte COPY
 *     test-files CARD PATH -        it is refused
 *     test-files selector FILE      print what it names, or "odd"
 *     test-files kernel FILE        the same for the first part of two, which looks for the kernel only
 *     test-files steps              every answer of step.c
 *     test-files trial WORD         the trial's next word, and what the start does
 *     test-files damage CARD PATH N N random damages: never a wild read, never a hang
 */
#include "../boot.h"
#include <stdio.h>
#include <stdlib.h>

int first_open(void);
int first_find(const char *path, struct file *file);
void first_give(struct start_told *told);

static u8 *disk;
static u32 disk_sectors, reads, broken_at;

int card_read(u32 sector, u64 to, u32 sectors, arrived_fn *arrived)
{
	if (++reads == broken_at)
		return BROKEN;
	if (reads > 100000) {
		puts("reads without end");
		exit(1);
	}
	/* The controller fails on a sector that the card does not have. */
	if (sector > disk_sectors || sectors > disk_sectors - sector)
		return BROKEN;
	if (arrived)
		arrived(0, sectors * SECTOR);
	memcpy((void *)to, disk + sector * SECTOR, sectors * SECTOR);
	if (arrived)
		arrived(sectors * SECTOR, 0);
	return OK;
}

static u8 *whole(const char *path, u32 *bytes)
{
	FILE *file = fopen(path, "rb");
	u8 *data;

	if (!file || fseek(file, 0, SEEK_END))
		exit(2);
	*bytes = ftell(file);
	rewind(file);
	data = malloc(*bytes + 1);
	if (!data || fread(data, 1, *bytes, file) != *bytes)
		exit(2);
	fclose(file);
	return data;
}

static u64 heard;
static void hear(u64 bytes, u64 to_come)
{
	if (bytes < heard) {
		puts("progress went back");
		exit(1);
	}
	heard = bytes;
	(void)to_come;
}

int main(int argc, char **argv)
{
	static struct file file;
	u32 bytes, i;
	u8 *data;

	if (argc == 3 && !strcmp(argv[1], "trial")) {
		u32 word = strtoul(argv[2], NULL, 16);
		int which = trial_step(&word);

		printf("%08x %d\n", word, which);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "selector")) {
		static struct choice choice;
		/* An exact allocation, so that a read past it is caught. */
		u8 *text = whole(argv[2], &bytes), *exact = malloc(bytes ? bytes : 1);

		memcpy(exact, text, bytes);
		if (choice_parse((char *)exact, bytes, &choice))
			puts("odd");
		else
			printf("%s\n%s\n%s\n%s\n", choice.kernel, choice.archive, choice.tree, choice.arguments);
		free(text);
		free(exact);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "kernel")) {
		char path[256];
		u8 *text = whole(argv[2], &bytes), *exact = malloc(bytes ? bytes : 1);

		memcpy(exact, text, bytes);
		puts(choice_kernel((char *)exact, bytes, path) ? choice_edited((char *)exact, bytes) ? "edited" : "odd" : path);
		free(text);
		free(exact);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "due")) {
		u8 *text = whole(argv[2], &bytes), *exact = malloc(bytes ? bytes : 1);

		memcpy(exact, text, bytes);
		puts(choice_word((char *)exact, bytes, "bird.start=1") ? "due" : "none");
		free(text);
		free(exact);
		return 0;
	}
	if (argc == 2 && !strcmp(argv[1], "steps")) {
		static const int said[] = { OK, ODD, BROKEN };
		u32 n;
		int k, alone;
#define SAY(what, answer) do { struct step s = answer; \
			printf("%s %u %d %d: %d %d\n", what, n, said[k], alone, s.next, s.write ? (int)s.count : -1); } while (0)

		for (n = 0; n < 256; n++)
			for (k = 0; k < 3; k++)
				for (alone = 0; alone < 2; alone++) {
					SAY("begin", step_begin(n));
					SAY("read", step_read(n, said[k], alone));
					SAY("uncounted", step_uncounted(said[k], alone));
					SAY("back", step_back(said[k], alone));
					SAY("no-uboot", step_no_uboot(n));
					SAY("spare", step_spare(said[k], true) ? step_count_spare() : step_read(n, said[k], alone));
					SAY("back-spare", step_back_spare(said[k]));
				}
		return 0;
	}
	/* Two files of one folder, and a name that isn't there. How many reads bring their chains, and how many are left for file_find()? */
	if (argc == 6 && !strcmp(argv[1], "both")) {
		struct file one[2], two[2];
		u32 ahead;

		disk = whole(argv[2], &bytes);
		disk_sectors = bytes / SECTOR;
		if (files_open() || file_find(argv[3], &one[0]) || file_find(argv[4], &two[0]) || files_open() || files_ahead(argv[5], NULL) != ODD ||
		    files_ahead(argv[3], argv[5]) != ODD)
			return 1;
		reads = 0;
		if (files_ahead(argv[3], argv[4]))
			return 1;
		ahead = reads;
		if (file_find(argv[3], &one[1]) || file_find(argv[4], &two[1]) || memcmp(&one[0], &one[1], 8 + one[0].extents * sizeof(one[0].at[0])) ||
		    memcmp(&two[0], &two[1], 8 + two[0].extents * sizeof(two[0].at[0])))
			return 1;
		printf("%u %u\n", ahead, reads - ahead);
		free(disk);
		return 0;
	}
	if (argc == 6 && !strcmp(argv[1], "damage")) {
		u32 used, done[3] = { 0 };

		disk = whole(argv[2], &bytes);
		disk_sectors = bytes / SECTOR;
		used = bytes - 32768 * SECTOR;
		srand(1);
		for (i = 0; i < (u32)atoi(argv[4]); i++) {
			u32 at[8], k;
			u8 was[8];
			int err;

			for (k = 0; k < 8; k++) {
				/* Half of them in the first 64 KiB: boot sector and FAT. */
				at[k] = 32768 * SECTOR + rand() % (k % 2 ? 65536 : used);
				was[k] = disk[at[k]];
				disk[at[k]] = k % 4 ? rand() : was[k] ^ 1 << rand() % 8;
			}
			reads = 0;
			broken_at = i % 5 ? 0 : 1 + rand() % 12;
			err = files_open();
			if (!err && i % 2)
				err = files_ahead(argv[3], i % 4 == 1 ? argv[5] : NULL);
			if (!err)
				err = file_find(argv[3], &file);
			if (!err) {
				u64 total = 0;

				for (k = 0; k < file.extents; k++)
					total += file.at[k].sectors;
				if (file.extents > EXTENTS || total != (file.bytes + SECTOR - 1) / SECTOR)
					return 1;
			}
			done[-err]++;
			for (k = 8; k--;)
				disk[at[k]] = was[k];
		}
		printf("found %u, odd %u, broken %u\n", done[0], done[1], done[2]);
		free(disk);
		return 0;
	}
	if (argc != 4)
		return 2;
	disk = whole(argv[1], &bytes);
	disk_sectors = bytes / SECTOR;
	i = !files_open() && !file_find(argv[2], &file);
	if (!strcmp(argv[3], "-"))
		return i ? 1 : 0;
	if (!i)
		return 1;
	/* Two parts: what the first has read of the folders, the second does not read again. */
	if (!first_open() && !first_find(argv[2], &file)) {
		static struct start_told told;
		struct file again;

		first_give(&told);
		reads = 0;
		if (files_take(&told) || file_find(argv[2], &again) || memcmp(&file, &again, sizeof(file.at[0]) * file.extents + 8))
			return 1;
		if (file.extents == 1 && reads)
			return 1;
		/* Nothing kept: a file in one piece needs one read at most for its chain, and finds the same. */
		told.kept_count = 0;
		if (files_take(&told) || files_ahead(argv[2], NULL))
			return 1;
		reads = 0;
		if (file_find(argv[2], &again) || memcmp(&file, &again, sizeof(file.at[0]) * file.extents + 8))
			return 1;
		if (file.extents == 1 && file.bytes / 128 / SECTOR < 60 && reads > 1)
			return 1;
	}
	data = aligned_alloc(64, (file.bytes + SECTOR + 63) & ~63UL);
	/* As boot.c with a faster card: two parts of the first piece come before the rest. */
	i = file.at[0].sectors / 2 < 128 ? file.at[0].sectors / 2 * 2 : 256;
	if (i && card_read(file.at[0].sector, (u64)data, i, NULL))
		return 1;
	if (file_read_rest(&file, (u64)data, i * SECTOR, hear))
		return 1;
	disk = whole(argv[3], &bytes);
	printf("%u pieces\n", file.extents);
	return bytes != file.bytes || memcmp(disk, data, bytes) ? 1 : 0;
}
