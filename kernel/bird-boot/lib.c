// SPDX-License-Identifier: GPL-2.0-or-later
/* The few C library functions that zstd, libfdt and bird-boot call. */
#include "compat.h"

void *memcpy(void *to, const void *from, size_t n)
{
	u8 *t = to;
	const u8 *f = from;

	for (; n >= 16; n -= 16, t += 16, f += 16) {
		u64 a = get_unaligned((const u64 *)f), b = get_unaligned((const u64 *)(f + 8));

		put_unaligned(a, (u64 *)t);
		put_unaligned(b, (u64 *)(t + 8));
	}
	while (n--)
		*t++ = *f++;
	return to;
}

void *memmove(void *to, const void *from, size_t n)
{
	u8 *t = to;
	const u8 *f = from;

	if (t <= f || t >= f + n)
		return memcpy(to, from, n);
	for (; n >= 8; n -= 8)
		put_unaligned(get_unaligned((const u64 *)(f + n - 8)), (u64 *)(t + n - 8));
	while (n--)
		t[n] = f[n];
	return to;
}

void *memset(void *to, int value, size_t n)
{
	u8 *t = to;
	u64 v = (value & 0xff) * 0x0101010101010101UL;

	for (; n >= 8; n -= 8, t += 8)
		put_unaligned(v, (u64 *)t);
	while (n--)
		*t++ = value;
	return to;
}

int memcmp(const void *a, const void *b, size_t n)
{
	const u8 *p = a, *q = b;

	for (; n; n--, p++, q++)
		if (*p != *q)
			return *p - *q;
	return 0;
}

void *memchr(const void *s, int c, size_t n)
{
	const u8 *p = s;

	for (; n; n--, p++)
		if (*p == (u8)c)
			return (void *)p;
	return NULL;
}

size_t strnlen(const char *s, size_t n)
{
	size_t i = 0;

	while (i < n && s[i])
		i++;
	return i;
}

size_t strlen(const char *s)
{
	return strnlen(s, ~0UL);
}

int strcmp(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return (u8)*a - (u8)*b;
}

char *strrchr(const char *s, int c)
{
	const char *found = NULL;

	do {
		if (*s == (char)c)
			found = s;
	} while (*s++);
	return (char *)found;
}
