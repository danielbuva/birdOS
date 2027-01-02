/* Original end-to-end bird-ask invocation adapter. No physical input or panel. */
#include "bird-kit.h"
#include <assert.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define P(k) {KIT_PRESS, KIT_##k}
#define C(k) {KIT_CHAR, k}
static const struct kit_event pad_edit[] = {
    P(A), P(L1), P(RIGHT), P(A), P(X), P(Y), P(DOWN), P(A),
    /* Reset highlight and page without editing so the final whole canvas is
     * comparable to the keyboard route's still-unmoved on-screen keyboard. */
    P(UP), P(LEFT), P(Y), P(Y), P(START)
};
static const struct kit_event keys_edit[] = {
    C('1'), C(KIT_KEY_LEFT), C('2'), C(' '), C('W'), C(KIT_KEY_ENTER)
};
static const struct kit_event pad_unicode[] = {P(B), P(A), P(START)};
static const struct kit_event keys_unicode[] = {C(KIT_KEY_DELETE), C('1'), C(KIT_KEY_ENTER)};
static const struct kit_event pad_back[] = {P(A), P(SELECT)};
static const struct kit_event keys_back[] = {C('1'), C(KIT_KEY_ESCAPE)};
#undef C
#undef P

static const struct kit_event *script;
static size_t step, count;

static struct kit_event wait_event(int delay, void *data)
{
    (void)data;
    assert(delay == -1 && step < count);
    if (step + 1 == count) {
        /* The actual GUI state just before the final explicit accept/back. */
        const char *path = getenv("BIRD_ASK_FIXTURE_FRAME");
        assert(path && *path);
        FILE *out = fopen(path, "wb");
        assert(out);
        for (int y = 0; y < KIT_H; y++)
            assert(fwrite(kit_read_row(y), sizeof(uint32_t), KIT_W, out) == KIT_W);
        assert(!fclose(out));
    }
    return script[step++];
}

bool __wrap_kit_open(int flags)
{
    /* Actual bird-ask invokes KIT_KEYBOARD. Substitute the documented
     * input/window seam, the same one a window owner supplies. */
    assert(flags == KIT_KEYBOARD);
    const char *route = getenv("BIRD_ASK_FIXTURE_ROUTE");
    assert(route && *route);
#define SELECT_ROUTE(name) if (!strcmp(route, #name)) { script = name; count = sizeof(name)/sizeof(*name); }
    SELECT_ROUTE(pad_edit)
    else SELECT_ROUTE(keys_edit)
    else SELECT_ROUTE(pad_unicode)
    else SELECT_ROUTE(keys_unicode)
    else SELECT_ROUTE(pad_back)
    else SELECT_ROUTE(keys_back)
    else abort();
#undef SELECT_ROUTE
    kit_open_inside(wait_event, NULL);
    return true;
}

/* Only the two provided ordinary layout fixtures may be opened by the kit;
 * actual keyboard, panel, system or card paths cannot be reached. */
int __real_open(const char *, int, ...);
int __wrap_open(const char *path, int flags, ...)
{
    assert(!strcmp(path, getenv("KIT_LAYOUT")) || !strcmp(path, getenv("KIT_LAYOUT_STYLE")));
    assert(flags == (O_RDONLY | O_CLOEXEC));
    return __real_open(path, flags);
}
int __wrap_ioctl(int fd, unsigned long request, ...)
{ (void)fd; (void)request; abort(); }
int __wrap_poll(struct pollfd *fds, nfds_t n, int timeout)
{ (void)fds; (void)n; (void)timeout; abort(); }
