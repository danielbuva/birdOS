/* Q6h: actual Free Games entry, original generated metadata, no fetch. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../../apps/kit/bird-kit.h"
#include "first-picture-fixture.h"

static unsigned opens, waits, closes, after;
static char expected[600];
static struct kit_event no_input(int timeout,void *data){
    (void)timeout;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static bool open_fixture(int flags){
    assert(flags==0);opens++;kit_open_inside(no_input,NULL);return true;
}
static struct kit_event wait_fixture(int timeout){
#ifdef BIRD_FIRST_PICTURE
    measure_end();
#endif
    assert(timeout==-1 && opens==1 && !after);waits++;
    unsigned ink=0;
    for(int y=80;y<230;y++) {
        const uint32_t *row=kit_read_row(y);
        for(int x=50;x<KIT_W-50;x++) ink+=row[x]==KIT_TEXT;
    }
    assert(ink);
#ifdef BIRD_FIRST_PICTURE
    first_picture_capture();
#endif
    return (struct kit_event){KIT_QUIT,0};
}
static void close_fixture(void){closes++;}
static int exit_cleanup(const char *path){
    /* Exit housekeeping follows the picture; no file is unlinked here. */
    assert(waits==1 && !strcmp(path,expected));
    after++;errno=ENOENT;return -1;
}
#define main app_main
#define kit_open open_fixture
#define kit_wait_press wait_fixture
#define kit_close close_fixture
#define unlink exit_cleanup
#include "../../../apps/games/games.c"
#undef main

int main(int argc,char **argv){
#ifdef BIRD_FIRST_PICTURE
    assert(argc==3);
#else
    assert(argc==2);
#endif
    assert(!setenv("BIRD_ROMS",argv[1],1));
    assert(!unsetenv("BIRD_CHANGED"));
    snprintf(expected,sizeof expected,"%s/.games-download",argv[1]);
    assert(sizeof(shelves)/sizeof(*shelves)==2);
    assert(!strcmp(shelves[0].system,"GB") && shelves[0].count==2);
    assert(!strcmp(shelves[1].system,"GBC") && shelves[1].count==1);
#ifdef BIRD_FIRST_PICTURE
    first_picture_begin(argv[2]);
#endif
    assert(!app_main());
    assert(waits==1 && after==1 && closes==1 && wifi_in==-1 && wifi==0);
#ifndef BIRD_FIRST_PICTURE
    puts("PASS first shelf picture from compiled original catalogue; no player, network or child");
#endif
    return 0;
}
