/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * One Brotli half of a kernel from pair.py, wherever its bytes and its memory
 * are. pair.c gives each core one, small-kernel.c in U-Boot does one after the other.
 */
#ifndef HALVES_H
#define HALVES_H

#include "branch.h"
#include "pair.h"
#include <brotli/decode.h>
#include <linux/xxhash.h>

#define FEED	0x2000UL		/* packed bytes at once, below 1 ms */

struct half {
	BrotliDecoderState *state;
	struct xxh64_state hash;
	u64 used, whole;		/* packed bytes */
	u64 at, end;			/* where its Image bytes go */
	u64 memory, memory_end;
	u32 part, parts;		/* the bytes of a word that is not whole yet */
	bool finished, failed;
} __attribute__((aligned(64)));

static struct half half[2];
static struct pair_head head;		/* a copy: the card has yet to send the real one */
static const u8 *source;
static u64 image_at;
static void *take(void *of, size_t bytes)
{
	struct half *h = of;
	u64 at = h->memory;

	bytes = (bytes + 63) & ~63UL;
	if (bytes > h->memory_end - at)
		return NULL;
	h->memory = at + bytes;
	return (void *)at;
}

static void keep(void *of, void *what)
{
	(void)of;
	(void)what;
}

/* Turns of 64 KiB, first half first, then what is left of the first and of the second. */
static u64 place_of(u32 which, u64 used, u64 *run)
{
	u64 turns = (head.packed[0] < head.packed[1] ? head.packed[0] : head.packed[1]) / PAIR_TURN;
	u64 rest = used - turns * PAIR_TURN;

	if (used < turns * PAIR_TURN) {
		*run = PAIR_TURN - used % PAIR_TURN;
		return sizeof(head) + (2 * (used / PAIR_TURN) + which) * PAIR_TURN + used % PAIR_TURN;
	}
	*run = head.packed[which] - used;
	return sizeof(head) + 2 * turns * PAIR_TURN + rest +
	       (which ? head.packed[0] - turns * PAIR_TURN : 0);
}

/* The decoder's bytes on their way to the Image, whole words at a time. */
static bool put(struct half *h, const u8 *from, u64 bytes)
{
	if (bytes > h->end - h->at - h->parts)
		return false;
	for (; h->parts && bytes; bytes--) {
		h->part |= (u32)*from++ << 8 * h->parts;
		if (++h->parts < 4)
			continue;
		*(u32 *)h->at = branch_undo(h->part, h->at - image_at);
		h->at += 4;
		h->part = h->parts = 0;
	}
	if (bytes >= 4) {
		u64 at = h->at, room = bytes & ~3UL;

		/* Both BL and ADRP need these bits; every other word is unchanged.
		 * This output is separate from the half metadata, so advance once. */
		for (u64 i = 0; i < room; i += 4) {
			u32 word = get_unaligned((const u32 *)(from + i));
			if ((word & 0x98000000) == 0x90000000)
				word = branch_undo(word, at + i - image_at);
			*(u32 *)(at + i) = word;
		}
		h->at += room;
		from += room;
		bytes -= room;
	}
	for (; bytes; bytes--)
		h->part |= (u32)*from++ << 8 * h->parts++;
	return true;
}

/* One helping of what is there. False when this half has nothing to do now. */
static bool feed(u32 which, u64 there)
{
	struct half *h = &half[which];
	BrotliDecoderResult result;
	const u8 *next;
	size_t left, none = 0;
	u64 at, run;

	if (h->finished || h->failed)
		return false;
	at = place_of(which, h->used, &run);
	left = run < FEED ? run : FEED;
	if (there < at + left)
		return false;
	next = source + at;
	xxh64_update(&h->hash, next, left);
	h->used += left;
	do {
		result = BrotliDecoderDecompressStream(h->state, &left, &next, &none, NULL, NULL);
		while (BrotliDecoderHasMoreOutput(h->state)) {
			size_t bytes = 0;
			const u8 *from = BrotliDecoderTakeOutput(h->state, &bytes);

			if (!put(h, from, bytes))
				goto failed;
		}
	} while (result == BROTLI_DECODER_RESULT_NEEDS_MORE_OUTPUT);
	if (result == BROTLI_DECODER_RESULT_NEEDS_MORE_INPUT && !left && h->used < h->whole)
		return true;
	if (result != BROTLI_DECODER_RESULT_SUCCESS || left || h->used != h->whole ||
	    h->at + h->parts != h->end || xxh64_digest(&h->hash) != head.hash[which])
		goto failed;
	for (at = h->at; h->parts; h->parts--, h->part >>= 8)
		*(u8 *)at++ = h->part;
	h->finished = true;
	return true;
failed:
	h->failed = true;
	return false;
}

static bool halves_mark(const void *start)
{
	const struct pair_head *h = start;
	static const u32 mark[4] = { 0x184d2a5b, sizeof(*h) - 8, 0x366d7261, 0x00322d34 };

	return !memcmp(h, mark, sizeof(mark));
}

/* first: the head, perhaps ahead of the read to from. The Image goes to to. */
static bool halves_known(const struct pair_head *first, u64 from, u64 bytes, u64 to, u64 room)
{
	head = *first;
	source = (const u8 *)from;
	image_at = to;
	return halves_mark(&head) && (u64)head.packed[0] + head.packed[1] + sizeof(head) == bytes &&
	       head.packed[0] && head.packed[1] && head.image <= room &&
	       head.split && head.split < head.image && !(head.split & 3);
}

static bool half_begin(int i, u64 memory, u64 bytes)
{
	struct half *h = &half[i];

	h->memory = memory;
	h->memory_end = memory + bytes;
	h->whole = head.packed[i];
	h->at = image_at + (i ? head.split : 0);
	h->end = image_at + (i ? head.image : head.split);
	h->state = BrotliDecoderCreateInstance(take, keep, h);
	if (!h->state)
		return false;
	xxh64_reset(&h->hash, 0);
	xxh64_update(&h->hash, &head, offsetof(struct pair_head, hash));	/* the sizes too */
	return true;
}
#endif
