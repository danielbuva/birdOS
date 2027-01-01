/* V3: actual script-kit ordinary list renderer, original in-memory rows.
 * No script, process, updater, file writes, or service. */
#define main ask_program_main
#include "../../../apps/kit/bird-ask.c"
#undef main
#include <assert.h>
#include "first-picture-fixture.h"

#ifdef ASK_COPY_CHECK
/* Native link-time count only; the guest dispatch recipe is unchanged. */
static size_t list_copy_bytes, list_copy_calls;
void *__real_memmove(void *, const void *, size_t);
void *__wrap_memmove(void *dest, const void *src, size_t bytes)
{
    if (dest == rows && src == rows + 3) {
        list_copy_bytes += bytes;
        list_copy_calls++;
    }
    return __real_memmove(dest,src,bytes);
}
static void check_copy(int pairs)
{
    assert(pairs ? list_copy_calls == 1 : list_copy_calls <= 1);
    assert(list_copy_bytes == (size_t)pairs*2*sizeof(*rows));
    list_copy_calls = list_copy_bytes = 0;
}
#endif

static struct kit_event idle(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}
#ifdef KIT_FIRST_PICTURE_PIXELS
/* Normal successive lists: the prior longer list must not affect a new one. */
static void check_list(int pairs)
{
    static char names[16][24], values[16][24], selected[16];
    static uint32_t previous[KIT_W*KIT_H];
    for (int attempt = 0; attempt < 2; attempt++) {
        if (attempt) memset(rows, 0, sizeof(rows));
        rows[0] = "list"; rows[1] = "ORIGINAL LIST";
        rows[2] = "A SELECT   B BACK";
        snprintf(selected, sizeof(selected), "%d", pairs ? pairs - 1 : 0);
        rows[3] = selected;
        for (int i = 0; i < pairs; i++) {
            snprintf(names[i], sizeof(names[i]), "Original %d", i+1);
            snprintf(values[i], sizeof(values[i]), "Choice %d", i+1);
            rows[4+i*2] = names[i];
            rows[5+i*2] = values[i];
        }
        assert(screen(4+2*pairs) == 3 && paired);
#ifdef ASK_COPY_CHECK
        check_copy(pairs);
#endif
        for (int i = 0; i < pairs; i++) {
            assert(!strcmp(label(NULL,i),names[i]));
            assert(!strcmp(value(NULL,i),values[i]));
        }
        if (!attempt) memcpy(previous,kit_canvas(),sizeof(previous));
        else assert(!memcmp(previous,kit_canvas(),sizeof(previous)));
    }
}
#endif

int main(int argc, char **argv)
{
    assert(argc == 2);
    static char *original[] = {"list", "ORIGINAL LIST", "A SELECT   B BACK", "2",
        "Alpha", "One", "Bravo", "Two", "Charlie", "Three", "Delta", "Four",
        "Echo", "Five", "Foxtrot", "Six", "Golf", "Seven", "Hotel", "Eight",
        "India", "Nine", "Juliet", "Ten", "Kilo", "Eleven", "Lima", "Twelve"};
    for (unsigned i = 0; i < sizeof(original) / sizeof(original[0]); i++)
        rows[i] = original[i];
    first_picture_begin(argv[1]);
    kit_open_inside(idle, NULL);
    int result = screen(sizeof(original) / sizeof(original[0]));
    measure_end();
    assert(result == 3 && paired && !strcmp(label(NULL, 2), "Charlie") &&
           !strcmp(value(NULL, 2), "Three"));
#ifdef ASK_COPY_CHECK
    check_copy(12);
#endif
    first_picture_capture();
#ifdef KIT_FIRST_PICTURE_PIXELS
    check_list(1); check_list(16); check_list(12); check_list(0); check_list(1);
#endif
    return 0;
}
