#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bird-kit.h"
static FILE *output;
static unsigned route;
static bool kit_open_fixture(int flags);
static struct kit_event kit_wait_fixture(int timeout);
static void kit_close_fixture(void) {}
#define kit_open kit_open_fixture
#define kit_wait_press kit_wait_fixture
#define kit_close kit_close_fixture
#define main shortcuts_app_main
#include "SHORTCUT_SOURCE"
#undef main
#undef kit_open
#undef kit_wait_press
#undef kit_close

static struct kit_event no_event(int limit, void *data) {
    (void)limit; (void)data; return (struct kit_event){KIT_QUIT,0};
}
static bool kit_open_fixture(int flags) {
    assert(flags == 0); kit_open_inside(no_event,NULL); return true;
}
static struct kit_event kit_wait_fixture(int timeout) {
    static const int keys[] = {KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_DOWN,KIT_UP,KIT_RIGHT,KIT_LEFT,KIT_UP,KIT_B};
    assert(timeout == -1);
    assert(route < sizeof(keys)/sizeof(*keys));
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,output)==(size_t)KIT_W*KIT_H);
    const int key = getenv("SHORTCUT_INITIAL") ? KIT_B : keys[route];
    route++; return (struct kit_event){KIT_PRESS,key};
}
int main(int argc,char **argv) {
    assert(argc==3);
    assert(!setenv("BIRD_STATE",argv[1],1));
    output=fopen(argv[2],"wb"); assert(output);
    assert(!shortcuts_app_main());
    assert(!fclose(output)); assert(route==(getenv("SHORTCUT_INITIAL") ? 1 : 16));
}
