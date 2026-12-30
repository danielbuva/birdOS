/* H4: execute the native per-game default decision with two ordinary
 * synthetic physical configurations. No device node or card is opened. */
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#define ROMS "/fictional/roms/"
#define DATA "/fictional/data"
#define DPAD_STICKS "fixture-sticks"
static int stick_count;
static unsigned reads;
static ssize_t load(const char *path, char *out, size_t size)
{
    assert(!strcmp(path, DPAD_STICKS) && size >= 3);
    reads++;
    out[0] = stick_count ? '1' : '0';
    out[1] = '\n'; out[2] = 0;
    return 2;
}
static bool missing(const char *path) { (void)path; assert(0); return false; }
static bool store(const char *path, const char *text)
{ (void)path; (void)text; assert(0); return false; }
#include "../../../tools/system/bird-dpad.h"

int main(void)
{
    static const char *const systems[] = {"n64", "psx", "nds", "dreamcast", "psp", "gba"};
    unsigned count = 0;
    for (int physical = 0; physical <= 2; physical += 2) {
        stick_count = physical;
        for (unsigned i = 0; i < sizeof systems / sizeof *systems; i++) {
            char name[128];
            snprintf(name, sizeof name, ROMS "%s/Original Diagnostic", systems[i]);
            reads = 0;
            assert(dpad_usual(name) == (i == 0 && !physical));
            assert(reads == (i == 0));
            count++;
        }
    }
    printf("PASS %u native system/default comparisons; only stickless N64 defaults to the virtual stick\n", count);
    return 0;
}
