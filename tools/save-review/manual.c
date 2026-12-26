// SPDX-License-Identifier: GPL-2.0-or-later
#define main original_save_test
#include "check-save.c"
#undef main

int main(int argc, char **argv)
{
    const char *slot = "game.state1";
    assert(argc == 2 && bird_save_buffer(slot, "old", 3, false));
    struct bird_previous undo = {-1, 0};
    struct bird_save *out = bird_save_begin(slot, false);
    assert(out && bird_save_chunk(out, "new", 3));
    sync_error = !strcmp(argv[1], "manual-control") ? 1 : 2;
    assert(!bird_save_end(out, true, &undo));
    if (sync_error == 1) {
        expect(slot, "old");
        return 0;
    }
    expect(slot, "new");
    if (undo.fd < 0) {
        puts("FAIL reported failure, slot changed to new and old Undo descriptor discarded");
        return 1;
    }
    char buf[3];
    assert(pread(undo.fd, buf, sizeof(buf), 0) == 3 && !memcmp(buf, "old", 3));
    close(undo.fd);
}
