/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * What U-Boot's copies of zstd, xxhash and libfdt, and the panel wake, expect
 * from the kernel-style headers around them. build.sh gives them empty files
 * by those names and includes this one first.
 */
#ifndef COMPAT_H
#define COMPAT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <limits.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint8_t __u8;
typedef uint32_t __u32;
typedef uint64_t __u64;
typedef unsigned long ulong;
typedef long ssize_t;

void *memcpy(void *to, const void *from, size_t n);
void *memmove(void *to, const void *from, size_t n);
void *memset(void *to, int value, size_t n);
int memcmp(const void *a, const void *b, size_t n);
void *memchr(const void *s, int c, size_t n);
size_t strlen(const char *s);
size_t strnlen(const char *s, size_t n);
int strcmp(const char *a, const char *b);
int strncmp(const char *a, const char *b, size_t n);
char *strchr(const char *s, int c);
char *strrchr(const char *s, int c);
unsigned long strtoul(const char *s, char **end, int base);

#ifdef __aarch64__
#define __packed		__attribute__((packed))
#undef __always_inline
#define __always_inline		inline __attribute__((always_inline))
#define __force
#define noinline		__attribute__((noinline))
#ifndef __cold
#define __cold			__attribute__((cold))
#endif
#define __section(name)		__attribute__((section(name)))
#define likely(x)		__builtin_expect(!!(x), 1)
#define unlikely(x)		__builtin_expect(!!(x), 0)
#define fallthrough		__attribute__((fallthrough))
#define EINVAL			22
#define WARN_ON(x)		((void)(x))
#define assert(x)		((void)0)
#define pr_debug(...)		do { } while (0)
#define EXPORT_SYMBOL(x)
#define EXPORT_SYMBOL_GPL(x)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)

#define __LITTLE_ENDIAN		1234	/* zstd and xxhash only ask whether it is there */
#define swab32(x)		__builtin_bswap32(x)
#define swab64(x)		__builtin_bswap64(x)
#define get_unaligned(p) \
	({ const struct { __typeof__(*(p)) v; } __packed *q_ = (const void *)(p); q_->v; })
#define put_unaligned(x, p) \
	do { struct { __typeof__(*(p)) v; } __packed *q_ = (void *)(p); q_->v = (x); } while (0)
static inline u16 get_unaligned_le16(const void *p) { return get_unaligned((const u16 *)p); }
static inline u32 get_unaligned_le32(const void *p) { return get_unaligned((const u32 *)p); }
static inline u64 get_unaligned_le64(const void *p) { return get_unaligned((const u64 *)p); }
static inline u32 get_unaligned_be32(const void *p) { return swab32(get_unaligned_le32(p)); }
static inline u64 get_unaligned_be64(const void *p) { return swab64(get_unaligned_le64(p)); }
static inline void put_unaligned_le16(u16 v, void *p) { put_unaligned(v, (u16 *)p); }
static inline void put_unaligned_le32(u32 v, void *p) { put_unaligned(v, (u32 *)p); }
static inline void put_unaligned_le64(u64 v, void *p) { put_unaligned(v, (u64 *)p); }
static inline void put_unaligned_be32(u32 v, void *p) { put_unaligned(swab32(v), (u32 *)p); }
static inline void put_unaligned_be64(u64 v, void *p) { put_unaligned(swab64(v), (u64 *)p); }
static inline u64 div_u64(u64 a, u32 b) { return a / b; }

/* Registers */
#define isb()			asm volatile("isb" : : : "memory")
#define readl(a) \
	({ u32 v_; asm volatile("ldr %w0, [%1]" : "=r" (v_) : "r" ((ulong)(a)) : "memory"); v_; })
#define writel(v, a) \
	asm volatile("dsb st; str %w0, [%1]" : : "r" ((u32)(v)), "r" ((ulong)(a)) : "memory")
#define clrsetbits_le32(a, c, s) writel((readl(a) & ~(u32)(c)) | (u32)(s), a)
#define setbits_le32(a, s)	clrsetbits_le32(a, 0, s)
#define clrbits_le32(a, c)	clrsetbits_le32(a, c, 0)

/* bird-panel-hook.c */
extern bool bird_safe;
bool bird_panel_start(const void *fdt);
bool bird_panel_begin(int which);
void bird_panel_poll(void);
int bird_panel_result(void *cells);
#define SUNXI_PIO_BASE		0x0300b000
#define SUNXI_GPIO_INPUT	0
#define SUNXI_GPIO_OUTPUT	1
#endif

#endif
