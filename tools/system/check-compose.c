// SPDX-License-Identifier: MIT
/* Guest only. Feed every sequence from the text parser to the locale table. */
#define _POSIX_C_SOURCE 200809L
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <xkbcommon/xkbcommon-compose.h>

#define DATA "/usr/share/X11/locale/en_US.UTF-8/Compose"

static void override(struct xkb_context *ctx)
{
    char path[] = "/tmp/compose-XXXXXX";
    int fd = mkstemp(path);
    assert(fd >= 0);
    FILE *out = fdopen(fd, "w");
    assert(out);
    fputs("include \"%L\"\n<Multi_key> <F3> : \"bird\"\n", out);
    assert(!fclose(out));
    assert(!setenv("XCOMPOSEFILE", path, 1));
    struct xkb_compose_table *t = xkb_compose_table_new_from_locale(ctx, "C.utf8", 0);
    assert(t);
    assert(!unlink(path));
    struct xkb_compose_state *s = xkb_compose_state_new(t, 0);
    assert(s);
    xkb_compose_table_unref(t);
    char buf[8];
    xkb_compose_state_feed(s, XKB_KEY_dead_acute);
    xkb_compose_state_feed(s, XKB_KEY_e);
    assert(xkb_compose_state_get_utf8(s, buf, sizeof buf) == 2 && !strcmp(buf, "é"));
    xkb_compose_state_feed(s, XKB_KEY_Multi_key);
    xkb_compose_state_feed(s, XKB_KEY_F3);
    assert(xkb_compose_state_get_utf8(s, buf, sizeof buf) == 4 && !strcmp(buf, "bird"));
    xkb_compose_state_unref(s);
}

int main(void)
{
    struct xkb_context *ctx = xkb_context_new(XKB_CONTEXT_NO_DEFAULT_INCLUDES);
    assert(ctx);
    FILE *file = fopen(DATA, "rb");
    assert(file);
    struct xkb_compose_table *text = xkb_compose_table_new_from_file(
        ctx, file, "C.UTF-8", XKB_COMPOSE_FORMAT_TEXT_V1, 0);
    assert(text);
    assert(!fclose(file));
    struct xkb_compose_table *t = xkb_compose_table_new_from_locale(ctx, "C.UTF-8", 0);
    assert(t);
    struct xkb_compose_table_iterator *a = xkb_compose_table_iterator_new(text);
    struct xkb_compose_table_iterator *b = xkb_compose_table_iterator_new(t);
    struct xkb_compose_state *s = xkb_compose_state_new(t, 0);
    assert(a && b && s);
    unsigned count = 0;
    for (;;) {
        struct xkb_compose_table_entry *e = xkb_compose_table_iterator_next(a);
        struct xkb_compose_table_entry *f = xkb_compose_table_iterator_next(b);
        if (!e) { assert(!f); break; }
        assert(f);
        size_t n, m;
        const xkb_keysym_t *seq = xkb_compose_table_entry_sequence(e, &n);
        const xkb_keysym_t *got = xkb_compose_table_entry_sequence(f, &m);
        assert(n && n == m && !memcmp(seq, got, n * sizeof *seq));
        assert(xkb_compose_table_entry_keysym(e) == xkb_compose_table_entry_keysym(f));
        assert(!strcmp(xkb_compose_table_entry_utf8(e), xkb_compose_table_entry_utf8(f)));
        for (size_t i = 0; i < n; i++)
            assert(xkb_compose_state_feed(s, seq[i]) == XKB_COMPOSE_FEED_ACCEPTED);
        assert(xkb_compose_state_get_status(s) == XKB_COMPOSE_COMPOSED);
        char result[128];
        assert(xkb_compose_state_get_utf8(s, result, sizeof result) > 0);
        assert(!strcmp(xkb_compose_table_entry_utf8(e), result));
        assert(xkb_compose_table_entry_keysym(e) == xkb_compose_state_get_one_sym(s));
        xkb_compose_state_reset(s);
        count++;
    }
    printf("Compose %zu-bit %u entries\n", 8 * sizeof(void *), count);
    assert(count == 5125);
    xkb_compose_state_unref(s);
    xkb_compose_table_iterator_free(b);
    xkb_compose_table_iterator_free(a);
    xkb_compose_table_unref(text);
    xkb_compose_table_unref(t);
    override(ctx);
    xkb_context_unref(ctx);
    return 0;
}
