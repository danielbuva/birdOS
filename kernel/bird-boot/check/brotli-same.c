// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Does the decoder with brotli.patch do what the original does, for whole and for damaged files?
 *
 *     brotli-same COUNT SEED FILE...
 *
 * Packs random pieces of the FILEs with random settings and damages 11 of 12. Both decoders get them in pieces
 * of 1 byte to all at once, each piece at the end of its own memory, so -fsanitize=address sees a read too far.
 * The result, the error and every byte have to be the same. The original's names begin with a_, the other's
 * with b_ (test-brotli-patch.py).
 */
#include <brotli/decode.h>
#include <brotli/encode.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define ROOM	(3u << 20)
#define DECODER(p) \
	BrotliDecoderState *p##_BrotliDecoderCreateInstance(brotli_alloc_func, brotli_free_func, void *); \
	void p##_BrotliDecoderDestroyInstance(BrotliDecoderState *); \
	BrotliDecoderResult p##_BrotliDecoderDecompressStream(BrotliDecoderState *, size_t *, const uint8_t **, \
							      size_t *, uint8_t **, size_t *); \
	const uint8_t *p##_BrotliDecoderTakeOutput(BrotliDecoderState *, size_t *); \
	BROTLI_BOOL p##_BrotliDecoderHasMoreOutput(const BrotliDecoderState *); \
	BrotliDecoderErrorCode p##_BrotliDecoderGetErrorCode(const BrotliDecoderState *); \
	/* As halves.h feeds it. */ \
	static struct answer p(const uint8_t *in, size_t bytes, size_t piece, uint8_t *out) \
	{ \
		BrotliDecoderState *state = p##_BrotliDecoderCreateInstance(NULL, NULL, NULL); \
		struct answer a = { BROTLI_DECODER_RESULT_NEEDS_MORE_INPUT, 0, 0 }; \
		uint8_t *memory = malloc(piece); \
		size_t used = 0; \
		do { \
			size_t left = bytes - used < piece ? bytes - used : piece, none = 0; \
			const uint8_t *next = memory + piece - left; \
			memcpy(memory + piece - left, in + used, left); \
			used += left; \
			do { \
				a.result = p##_BrotliDecoderDecompressStream(state, &left, &next, &none, NULL, NULL); \
				while (p##_BrotliDecoderHasMoreOutput(state)) { \
					size_t some = 0; \
					const uint8_t *from = p##_BrotliDecoderTakeOutput(state, &some); \
					if (some > ROOM - a.bytes) { \
						a.result = BROTLI_DECODER_RESULT_ERROR; \
						goto end; \
					} \
					memcpy(out + a.bytes, from, some); \
					a.bytes += some; \
				} \
			} while (a.result == BROTLI_DECODER_RESULT_NEEDS_MORE_OUTPUT); \
		} while (a.result == BROTLI_DECODER_RESULT_NEEDS_MORE_INPUT && used < bytes); \
		a.error = p##_BrotliDecoderGetErrorCode(state); \
	end: \
		p##_BrotliDecoderDestroyInstance(state); \
		free(memory); \
		return a; \
	}

struct answer {
	BrotliDecoderResult result;
	BrotliDecoderErrorCode error;
	size_t bytes;
};

DECODER(a)
DECODER(b)

static uint64_t state;

static size_t below(size_t limit)
{
	state ^= state << 13;
	state ^= state >> 7;
	state ^= state << 17;
	return (state >> 11) % limit;
}

int main(int count, char **words)
{
	static const size_t pieces[] = { 1, 7, 29, 100, 1000, 8192, 1 << 20 };
	static uint8_t all[16 << 20], data[600000], packed[2 << 20], hurt[2 << 20], first[ROOM], second[ROOM];
	long rounds, results[3] = { 0 };
	size_t have = 0;

	if (count < 4)
		return 2;
	rounds = atol(words[1]);
	state = 88172645463325252u ^ strtoull(words[2], NULL, 10) * 0x9e3779b97f4a7c15u;
	for (int i = 3; i < count; i++) {
		FILE *file = fopen(words[i], "rb");

		if (!file)
			return 2;
		have += fread(all + have, 1, sizeof(all) - have, file);
		fclose(file);
	}
	for (long round = 0; round < rounds; ) {
		size_t bytes = 1 + below(below(4) ? 40000 : sizeof(data) - 1), size = sizeof(packed);
		int slow = bytes < 60000;

		if (bytes > have)
			bytes = have;
		memcpy(data, all + below(have - bytes + 1), bytes);
		/* Long runs that repeat 1 to 12 bytes */
		for (int runs = below(3) ? 0 : 8; runs; runs--) {
			size_t back = 1 + below(12), at = back + below(bytes), end = at + below(3000);

			for (; at < end && at < bytes; at++)
				data[at] = data[at - back];
		}
		if (!BrotliEncoderCompress(below(8) ? 5 + below(6) : slow ? 11 : 9, below(3) ? 10 + below(8) : 22,
					   (BrotliEncoderMode)below(3), bytes, data, &size, packed))
			return 2;
		for (int hurts = 0; hurts < 12; hurts++, round++) {
			size_t piece = pieces[below(7)], cut = size, least;
			struct answer one, two;

			memcpy(hurt, packed, size);
			for (int i = hurts ? 1 + below(3) : 0; i; i--) {
				size_t at = below(size);

				hurt[at] = below(3) ? hurt[at] ^ (size_t)1 << below(8) : below(256);
			}
			if (hurts && hurts % 4 == 0)
				cut = 1 + below(size);
			if (piece < 100 && cut > 20000)
				piece = 8192;
			one = a(hurt, cut, piece, first);
			two = b(hurt, cut, piece, second);
			least = one.bytes < two.bytes ? one.bytes : two.bytes;
			if (one.result != two.result || one.error != two.error || memcmp(first, second, least) ||
			    (one.result && one.bytes != two.bytes) ||
			    (!hurts && (!one.result || one.bytes != bytes || memcmp(first, data, bytes)))) {
				printf("round %ld, damage %d, pieces of %zu: result %d and %d, error %d and %d, bytes %zu and %zu\n",
				       round, hurts, piece, one.result, two.result, one.error, two.error, one.bytes, two.bytes);
				return 1;
			}
			results[one.result]++;
		}
	}
	printf("%ld unpacked, %ld refused, %ld too short, all as before\n", results[1], results[0], results[2]);
	return 0;
}
