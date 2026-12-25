/* SPDX-License-Identifier: BSD-3-Clause
 *
 * The error correction and the CRC of a CD sector, sixteen bytes at a time.
 * For the bytes that ecc_compute_bytes() and the table in crc16() give.
 *
 * ECC, over the field of 256 with x^8 + x^4 + x^3 + x^2 + 1. For each code the
 * plain loop goes down one column of a table: a = 2 * (a ^ byte), b = b ^ byte.
 * Here all columns go down together.
 * CRC: x^16 + x^12 + x^5 + 1, highest bit first, folded with the carry-less
 * multiplication and finished by the table. */
#ifndef BIRD_CD_NEON_H
#define BIRD_CD_NEON_H
#include <arm_neon.h>
#include <stdint.h>
#include <string.h>


static inline uint8x16_t cd_twice(uint8x16_t v)
{
	return veorq_u8(vshlq_n_u8(v, 1), vandq_u8(vcltzq_s8(vreinterpretq_s8_u8(v)), vdupq_n_u8(0x1d)));
}

/* One code: rows of up to 96 bytes, step bytes apart, the row numbered back
 * starting 52 bytes earlier. Writes size bytes of each half. The last line is
 * ecchigh[ecclow[a] ^ b], a division by 3, half a byte at a time. */
static inline void cd_code(const uint8_t *from, int size, int rows, int step, int back, uint8_t *to)
{
	static const uint8_t low[16] = { 0x00, 0xf4, 0xf5, 0x01, 0xf7, 0x03, 0x02, 0xf6, 0xf3, 0x07, 0x06, 0xf2, 0x04, 0xf0, 0xf1, 0x05 };
	static const uint8_t high[16] = { 0x00, 0xfb, 0xeb, 0x10, 0xcb, 0x30, 0x20, 0xdb, 0x8b, 0x70, 0x60, 0x9b, 0x40, 0xbb, 0xab, 0x50 };
	uint8x16_t a[6], b[6];
	uint8_t one[96], two[96];
	int row, v, n = (size + 15) / 16;

#pragma GCC unroll 6
	for (v = 0; v < n; v++)
		a[v] = b[v] = vdupq_n_u8(0);
	for (row = 0; row < rows; row++, from += step)
	{
		if (row == back)
			from -= 52;
#pragma GCC unroll 6
		for (v = 0; v < n; v++)
		{
			uint8x16_t x = vld1q_u8(from + v * 16);
			b[v] = veorq_u8(b[v], x);
			a[v] = cd_twice(veorq_u8(a[v], x));
		}
	}
#pragma GCC unroll 6
	for (v = 0; v < n; v++)
	{
		uint8x16_t s = veorq_u8(cd_twice(a[v]), b[v]);
		s = veorq_u8(vqtbl1q_u8(vld1q_u8(low), vandq_u8(s, vdupq_n_u8(15))),
				vqtbl1q_u8(vld1q_u8(high), vshrq_n_u8(s, 4)));
		vst1q_u8(one + v * 16, s);
		vst1q_u8(two + v * 16, veorq_u8(b[v], s));
	}
	memcpy(to, one, size);
	memcpy(to + size, two, size);
}

/* Q goes down the diagonals of 26 rows of 43 halfwords. Turned round, a step
 * reads 26 neighbours, starting one further on each time. The rows are there
 * twice, so that none has to go round. */
static inline void cd_turn(const uint8_t *from, uint16_t *to)
{
	uint16x8_t r[8], s[8];
	int i, round;

#pragma GCC unroll 8
	for (i = 0; i < 8; i++)
		r[i] = vreinterpretq_u16_u8(vld1q_u8(from + i * 86));
#pragma GCC unroll 3
	for (round = 0; round < 3; round++)
	{
#pragma GCC unroll 4
		for (i = 0; i < 4; i++)
		{
			s[2 * i] = vzip1q_u16(r[i], r[i + 4]);
			s[2 * i + 1] = vzip2q_u16(r[i], r[i + 4]);
		}
#pragma GCC unroll 8
		for (i = 0; i < 8; i++)
			r[i] = s[i];
	}
#pragma GCC unroll 8
	for (i = 0; i < 8; i++)
	{
		vst1q_u16(to + i * 52, r[i]);
		vst1q_u16(to + i * 52 + 26, r[i]);
	}
}

static void cd_ecc(uint8_t *sector)
{
	uint16_t turned[43 * 52 + 8];
	uint8_t *data = sector + 12, head[4];
	int row, column;

	memcpy(head, data, 4);
	if (sector[15] == 2)		/* counts as 0 in mode 2 */
		memset(data, 0, 4);
	cd_code(data, 86, 24, 86, -1, data + 24 * 86);
	for (column = 0; column < 43; column += 8)
	{
		if (column > 35)
			column = 35;
		for (row = 0; row < 26; row += 8)
		{
			if (row > 18)
				row = 18;
			cd_turn(data + row * 86 + column * 2, turned + column * 52 + row);
		}
	}
	cd_code((uint8_t *)turned, 52, 43, 106, 26, data + 26 * 86);
	memcpy(data, head, 4);
}

/* A multiple of 16 bytes of data, folded into 16 that have the same CRC. The two
 * constants are x^192 and x^128, divided by the polynomial. */
__attribute__((target("+crypto")))
static uint32_t cd_fold(const uint8_t *data, uint32_t length, uint8_t *left)
{
	const poly64x2_t by = vreinterpretq_p64_u64(vcombine_u64(vcreate_u64(0x650b), vcreate_u64(0xaefc)));
	uint64x2_t x = vreinterpretq_u64_u8(vrev64q_u8(vld1q_u8(data)));
	uint32_t at;

	/* low half: the earlier eight bytes */
	x = veorq_u64(x, vcombine_u64(vcreate_u64(0xffffull << 48), vcreate_u64(0)));
	for (at = 16; at + 16 <= length; at += 16)
	{
		uint64x2_t next = vreinterpretq_u64_u8(vrev64q_u8(vld1q_u8(data + at)));
		uint64x2_t sum = veorq_u64(
			vreinterpretq_u64_p128(vmull_p64(vgetq_lane_p64(vreinterpretq_p64_u64(x), 0), vgetq_lane_p64(by, 0))),
			vreinterpretq_u64_p128(vmull_high_p64(vreinterpretq_p64_u64(x), by)));
		x = veorq_u64(vextq_u64(sum, sum, 1), next);
	}
	vst1q_u8(left, vrev64q_u8(vreinterpretq_u8_u64(x)));
	return at;
}
#endif
