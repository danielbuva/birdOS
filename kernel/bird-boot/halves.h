/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * One half of a kernel from pair.py, wherever its bytes and its memory are.
 * pair.c gives each core one, small-kernel.c in U-Boot does one after the other.
 * Brotli packs smaller, zstd unpacks sooner. ZSTD_HALVES, off, is for a START
 * whose KERNEL has zstd halves (README.md, "Halves that unpack sooner").
 */
#ifndef HALVES_H
#define HALVES_H

#include "branch.h"
#include "pair.h"
#include <linux/xxhash.h>
#ifdef ZSTD_HALVES
#define ZSTD_STATIC_LINKING_ONLY
#include <linux/zstd_lib.h>

#define FEED_US	1500UL			/* a block, 128 KiB of the Image at most */
#define WORK	0x30000UL
#define BRIDGE	0x20000UL		/* a packed block isn't larger than an unpacked one */
#else
#include <brotli/decode.h>

#define FEED	0x2000UL		/* packed bytes at once */
#define FEED_US	1000UL
#endif

struct half {
#ifdef ZSTD_HALVES
	ZSTD_DCtx *state;
	u8 *bridge, *plain;
	u64 made;
#else
	BrotliDecoderState *state;
#endif
	struct xxh64_state hash;
	u64 used, whole;		/* packed bytes */
	u64 at, end;			/* where its Image bytes go */
	u64 memory, memory_end;
	u32 part, parts;		/* the bytes of a word that is not whole yet */
	bool finished, failed;
} __attribute__((aligned(64)));

#ifdef MIDDLE
#include "middle.h"
#define HALVES 3			/* the third is the middle part */
static const u8 *middle_source;
#else
#define HALVES 2
#endif
static struct half half[HALVES];
static struct pair_head head;		/* a copy: the card has yet to send the real one */
static const u8 *source;
static u64 image_at;

#ifndef ZSTD_HALVES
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
#endif

/* Turns of 64 KiB, first half first, then what is left of the first and of the second. */
static u64 place_of(u32 which, u64 used, u64 *run)
{
#ifdef MIDDLE
	if (which == 2) {
		used += sizeof(struct middle_head);
		*run = MIDDLE_EACH - used % MIDDLE_EACH;
		if (*run > half[2].whole + sizeof(struct middle_head) - used)
			*run = half[2].whole + sizeof(struct middle_head) - used;
		return used / MIDDLE_EACH * MIDDLE_FILE + MIDDLE_DATA + used % MIDDLE_EACH;
	}
#endif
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

#ifdef MIDDLE
#define source_of(which)	((which) == 2 ? middle_source : source)
#define summed(which)	((which) < 2)		/* the middle part has a sum for every piece of what it becomes */
#else
#define source_of(which)	source
#define summed(which)	true
#endif

/* The decoder's bytes on their way to the Image, whole words at a time. */
static bool put(struct half *h, const u8 *from, u64 bytes)
{
	u64 at, i, whole;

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
	/* The word's place counts in registers, and most words are neither a BL nor an ADRP. */
	whole = bytes & ~3UL;
	for (at = h->at, i = 0; i < whole; i += 4) {
		u32 word = get_unaligned((const u32 *)(from + i));

		if ((word & 0x98000000) == 0x90000000)		/* what both have in common */
			word = branch_undo(word, at + i - image_at);
		*(u32 *)(at + i) = word;
	}
	h->at += whole;
	from += whole;
	bytes -= whole;
	for (; bytes; bytes--)
		h->part |= (u32)*from++ << 8 * h->parts++;
	return true;
}

/* Every packed byte was taken. False if that isn't this half. */
static bool complete(struct half *h, u32 which)
{
	u64 at = h->at;

	if (h->used != h->whole || h->at + h->parts != h->end || (summed(which) && xxh64_digest(&h->hash) != head.hash[which]))
		return false;
	for (; h->parts; h->parts--, h->part >>= 8)
		*(u8 *)at++ = h->part;
	h->finished = true;
	return true;
}

/* One helping of what is there. False when this half has nothing to do now. */
#ifdef ZSTD_HALVES
static bool feed(u32 which, u64 there)
{
	struct half *h = &half[which];
	const u8 *next;
	u64 at, run, done;
	size_t need, got;

	if (h->finished || h->failed)
		return false;
	/* A block's head or its body. The decoder wants all of it in one piece. */
	need = ZSTD_nextSrcSizeToDecompress(h->state);
	if (!need || need > BRIDGE || need > h->whole - h->used)
		goto failed;
	if (there <= place_of(which, h->used + need - 1, &run))
		return false;
	at = place_of(which, h->used, &run);
	next = source_of(which) + at;
	if (run < need) {
		for (done = 0; done < need; done += run) {
			at = place_of(which, h->used + done, &run);
			if (run > need - done)
				run = need - done;
			memcpy(h->bridge + done, source_of(which) + at, run);
		}
		next = h->bridge;
	}
	if (summed(which))
		xxh64_update(&h->hash, next, need);
	h->used += need;
	/* The decoder looks back at what it wrote, and that is the packed form of the calls. So the Image gets a copy. */
	got = ZSTD_decompressContinue(h->state, h->plain + h->made, h->memory_end - (u64)h->plain - h->made, next, need);
	if (ZSTD_isError(got) || !put(h, h->plain + h->made, got))
		goto failed;
	h->made += got;
	if (ZSTD_nextSrcSizeToDecompress(h->state) || complete(h, which))
		return true;
failed:
	h->failed = true;
	return false;
}
#else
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
	next = source_of(which) + at;
	if (summed(which))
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
	if (result == BROTLI_DECODER_RESULT_SUCCESS && !left && complete(h, which))
		return true;
failed:
	h->failed = true;
	return false;
}
#endif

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

/* What it is, and where it goes, is known. */
static __attribute__((always_inline)) inline bool half_open(struct half *h, u64 memory, u64 bytes)
{
#ifdef ZSTD_HALVES
	if (bytes < WORK + BRIDGE + (h->end - h->at))
		return false;
	h->bridge = (u8 *)memory + WORK;
	h->plain = h->bridge + BRIDGE;
	h->made = 0;
	h->state = ZSTD_initStaticDCtx((void *)memory, WORK);
	if (!h->state || ZSTD_isError(ZSTD_decompressBegin(h->state)))
		return false;
#else
	h->state = BrotliDecoderCreateInstance(take, keep, h);
	if (!h->state)
		return false;
#endif
	return true;
}

static bool half_begin(int i, u64 memory, u64 bytes)
{
	struct half *h = &half[i];

	h->memory = memory;
	h->memory_end = memory + bytes;
	h->whole = head.packed[i];
	h->at = image_at + (i ? head.split : 0);
	h->end = image_at + (i ? head.image : head.split);
	if (!half_open(h, memory, bytes))
		return false;
	xxh64_reset(&h->hash, 0);
	xxh64_update(&h->hash, &head, offsetof(struct pair_head, hash));	/* the sizes too */
	return true;
}
#endif
