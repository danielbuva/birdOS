/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What the part of drivers/of/fdt.c that unpacks a tree needs from Linux, for tree-walk.c. */
#include <libfdt.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t u32, __be32;
#define be32_to_cpup(p) __builtin_bswap32(*(p))
#define ALIGN(x, a) (((x) + (a) - 1) & ~((__typeof__(x))(a) - 1))
#define PTR_ALIGN(p, a) ((void *)ALIGN((uintptr_t)(p), (uintptr_t)(a)))
#define IS_ENABLED(x) 1
#define EINVAL 22
#define of_node_init(node) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_warn(...) (warned++)
#define pr_err(...) (warned++)
#define WARN_ON_ONCE(x) ({ bool is = (x); warned += is; is; })
extern int warned;

struct property { char *name; int length; void *value; struct property *next; };
struct device_node {
	const char *name;
	u32 phandle;
	u32 name_mask;			/* absent-names.patch */
	const char *full_name;
	struct property *properties;
	struct device_node *parent, *child, *sibling;
	long rest[8];
};

static inline bool of_fdt_device_is_available(const void *blob, unsigned long node) { return true; }
static inline u32 of_name_bit(const char *name)
{
	unsigned int bit = (unsigned char)name[0];

	if (bit && name[1])
		bit += 31 * (unsigned char)name[1] + 15 * (unsigned char)name[2];
	return 1U << (bit & 31);
}
static inline bool str_same(const char *a, const char *b) { return !strcmp(a, b); }
static inline const void *of_get_property(const struct device_node *node, const char *name, int *bytes)
{
	for (const struct property *p = node->properties; p; p = p->next)
		if (!strcmp(p->name, name))
			return p->value;
	return NULL;
}
