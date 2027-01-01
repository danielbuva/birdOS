/* Ordinary list values: preserve the old 63-byte copy and label-buffer reuse. */
#include "bird-kit.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static char input[96], shared[96], reference[64];
static int format_calls, recording;
static uint32_t pixels[KIT_W * KIT_H];

int __wrap_snprintf(char *dst, size_t count, const char *format, ...)
{
    va_list args;
    va_start(args, format);
    if (recording && !strcmp(format, "%s")) format_calls++;
    int rc = vsnprintf(dst, count, format, args);
    va_end(args);
    return rc;
}

static struct kit_event wait_one(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}

static const char *label(void *data, int row)
{
    (void)data; (void)row;
    strcpy(shared, "ORIGINAL LABEL");
    return shared;
}

static const char *value(void *data, int row)
{
    (void)row;
    if (data) return reference;
    strcpy(shared, input);
    return shared;
}

int main(void)
{
    const size_t lengths[] = {0, 1, 15, 62, 63, 64, 80};
    kit_open_inside(wait_one, NULL);
    for (unsigned n = 0; n < sizeof(lengths)/sizeof(lengths[0]); n++) {
        size_t length = lengths[n];
        for (size_t i = 0; i < length; i++) input[i] = 'A' + i % 26;
        input[length] = 0;
        size_t i=0;
        for (; i < sizeof(reference)-1 && input[i]; i++) reference[i]=input[i];
        reference[i]=0;
        struct kit_list list = {.count=1, .selected=0, .label=label, .value=value};
        kit_page("SETTINGS");
        recording = 1;
        kit_list_draw(&list);
        recording = 0;
        memcpy(pixels, kit_canvas(), sizeof(pixels));
        kit_page("SETTINGS");
        list.data = &list;
        kit_list_draw(&list);
        assert(!memcmp(pixels, kit_canvas(), sizeof(pixels)));
        assert(list.selected == 0 && !strcmp(shared, "ORIGINAL LABEL"));
    }
    assert(!format_calls);
    printf("PASS seven ordinary list values, preserved exact raster and reused label buffer, zero generic string formats\n");
}
