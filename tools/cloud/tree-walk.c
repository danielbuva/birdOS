/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 * Unpacks device trees with two versions of drivers/of/fdt.c and compares what they make, see check-tree-walk.py.
 * tree-walk ROUNDS SEED FILE...: the tree as it is, then with parts taken out as a loader does it, or damaged.
 */
#include "tree-walk.h"
#include <sys/mman.h>

int warned;
int old_nodes(const void *blob, void *mem, struct device_node *dad, struct device_node **out);
int new_nodes(const void *blob, void *mem, struct device_node *dad, struct device_node **out);

/* Each version's nodes stand in memory of their own, so the same place in both is the same distance from the beginning. */
static char *one, *other;
static size_t room;

static bool same_place(const void *a, const void *b)
{
	return a == b || ((const char *)a - one == (const char *)b - other && (size_t)((const char *)a - one) < room);
}

static bool same_node(const struct device_node *a, const struct device_node *b)
{
	const struct property *p = a->properties, *q = b->properties;
	const struct device_node *c = a->child, *d = b->child;

	if (!same_place(a, b) || !same_place(a->parent, b->parent) || a->phandle != b->phandle ||
	    strcmp(a->name, b->name) || strcmp(a->full_name, b->full_name))
		return false;
	for (; p && q; p = p->next, q = q->next)
		if (!same_place(p, q) || !same_place(p->value, q->value) || p->length != q->length || strcmp(p->name, q->name))
			return false;
	for (; c && d; c = c->sibling, d = d->sibling)
		if (!same_node(c, d))
			return false;
	return !p && !q && !c && !d;
}

static void take_out(char *blob)
{
	for (int i = 0; i < 12; i++) {
		int node = 0, bytes, prop;
		const char *name;

		for (int steps = random() % 260; steps && node >= 0; steps--)
			node = fdt_next_node(blob, node, NULL);
		if (node <= 0)
			continue;
		if (i % 6 == 5) {
			fdt_nop_node(blob, node);
			continue;
		}
		prop = fdt_first_property_offset(blob, node);
		for (int steps = random() % 5; steps && prop >= 0; steps--)
			prop = fdt_next_property_offset(blob, prop);
		if (prop < 0)
			continue;
		fdt_getprop_by_offset(blob, prop, &name, &bytes);
		fdt_nop_property(blob, node, name);
	}
}

static void damage(char *blob, int first, int bytes)
{
	static const uint32_t words[] = { 0, 1, 2, 3, 4, 9, 5000, 44000, 0x7fffffff, 0x80000000, 0xfffffff8, 0xffffffff };

	for (int hits = 1 + random() % 4; hits; hits--) {
		/* One in eight is in the head, behind the tree's length and before its version. */
		int at = random() % 8 ? first + random() % bytes : 8 + random() % 12;

		if (random() % 2)
			blob[at] = random();
		else
			*(uint32_t *)(blob + (at & ~3)) = __builtin_bswap32(words[random() % 12]);
	}
}

int main(int count, char **args)
{
	long rounds = atol(args[1]), same = 0, refused = 0, wrong = 0;
	static char data[1 << 20];

	srandom(atoi(args[2]));
	for (int file = 3; file < count; file++) {
		FILE *in = fopen(args[file], "rb");
		size_t bytes = fread(data, 1, sizeof(data), in), whole = (bytes + 4095) & ~4095UL;
		char *pages = mmap(0, whole + 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
		char *blob = pages + ((whole - bytes) & ~7UL);

		fclose(in);
		mprotect(pages + whole, 4096, PROT_NONE);	/* a read behind the tree ends the test */
		for (long round = 0; round < rounds; round++) {
			struct device_node dad[2] = { 0 }, *a = NULL, *b = NULL;
			bool under = round % 5 == 4;
			int size, size_new;

			memcpy(blob, data, bytes);
			if (round % 3 == 1)
				take_out(blob);
			else if (round)
				damage(blob, fdt_off_dt_struct(data), fdt_size_dt_struct(data));
			if (fdt_check_header(blob))
				continue;
			size = old_nodes(blob, NULL, under ? dad : NULL, NULL);
			size_new = new_nodes(blob, NULL, under ? dad + 1 : NULL, NULL);
			if (size <= 0 && size_new <= 0) {
				refused++;
				wrong += !round;
				continue;
			}
			if (size != size_new) {
				printf("round %ld: %d bytes, now %d\n", round, size, size_new);
				wrong++;
				continue;
			}
			room = size + 64;
			one = calloc(1, room);
			other = calloc(1, room);
			if (old_nodes(blob, one, under ? dad : NULL, &a) != size || new_nodes(blob, other, under ? dad + 1 : NULL, &b) != size)
				a = NULL;
			for (int i = 0; under && i < 2; i++)
				for (struct device_node *top = dad[i].child; top; top = top->sibling)
					top->parent = NULL;
			if (!a || !b || !same_node(a, b) || (under && !same_node(dad[0].child, dad[1].child))) {
				printf("round %ld: not the same tree\n", round);
				wrong++;
			} else {
				same++;
			}
			free(one);
			free(other);
		}
	}
	printf("%ld trees the same, %ld refused by both, %ld WRONG\n", same, refused, wrong);
	return wrong || !same;
}
