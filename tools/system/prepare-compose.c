// SPDX-License-Identifier: MIT
/* Host only. Emit C initializers, never a dump of the host's bit fields. */
#include "config.h"
#include "compose/table.h"
#include <stdio.h>

int main(void)
{
    struct xkb_context *ctx = xkb_context_new(XKB_CONTEXT_NO_DEFAULT_INCLUDES);
    if (!ctx)
        return 1;
    struct xkb_compose_table *t = xkb_compose_table_new_from_file(
        ctx, stdin, "C.UTF-8", XKB_COMPOSE_FORMAT_TEXT_V1, XKB_COMPOSE_COMPILE_NO_FLAGS);
    if (!t || t->nodes.size <= 1)
        return 1;
    printf("static const char bird_text[] = {");
    for (unsigned i = 0; i < t->utf8.size; ++i) {
        if (i % 16 == 0)
            putchar('\n');
        printf("0x%02x,", (unsigned)(unsigned char)t->utf8.item[i]);
    }
    puts("\n};\nstatic const struct compose_node bird_nodes[] = {");
    for (unsigned i = 0; i < t->nodes.size; ++i) {
        const struct compose_node *n = &t->nodes.item[i];
        printf("{.keysym=%u,.lokid=%u,.hikid=%u,", n->keysym, n->lokid, n->hikid);
        if (n->is_leaf)
            printf(".leaf={.is_leaf=1,.utf8=%u,.keysym=%u}},\n",
                   (unsigned)n->leaf.utf8, n->leaf.keysym);
        else
            printf(".internal={.eqkid=%u}},\n", n->internal.eqkid);
    }
    puts("};");
    fprintf(stderr, "Compose %u nodes, %u bytes of UTF-8\n", t->nodes.size, t->utf8.size);
    xkb_compose_table_unref(t);
    xkb_context_unref(ctx);
    return fflush(stdout) == 0 && !ferror(stdout) ? 0 : 1;
}
