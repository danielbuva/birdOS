/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Two arm64 instructions name an address by its distance: BL, and ADRP for
 * data. The same function called from ten places is ten different words. With
 * the distance counted from the start of the Image they are one word, and
 * zstd's file gets smaller. branch.py packs that way, this undoes it.
 * Every word can be undone from itself and its place alone, whatever it is.
 */
#ifndef BRANCH_H
#define BRANCH_H

static inline u32 branch_undo(u32 word, u32 at)
{
	u32 page;

	if (word >> 26 == 0x25)			/* bl: 26 bits, in words */
		return (word & 0xfc000000) | ((word - (at >> 2)) & 0x03ffffff);
	if ((word & 0x9f000000) != 0x90000000)
		return word;
	/* adrp: 21 bits, in pages. Only distances within 512 MiB were changed. */
	page = (word >> 29 & 3) | (word >> 3 & 0x1ffffc);
	if ((page + 0x20000) & 0x1c0000)
		return word;
	page = ((page - (at >> 12) + 0x20000) & 0x3ffff) - 0x20000;
	return (word & 0x9f00001f) | (page & 3) << 29 | (page & 0x1ffffc) << 3;
}
#endif
