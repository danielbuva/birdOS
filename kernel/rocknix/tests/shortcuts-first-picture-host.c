/* Q6g: actual Shortcuts initial display from one ordinary settings record. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../../apps/kit/bird-kit.h"
#include "first-picture-fixture.h"
#include "../../../apps/kit/bird-read.h"

static char expected[512];
static unsigned opens, lines, closes, waits, kit_opens, kit_closes;
static FILE *observed;
static FILE *read_fixture(const char *path){
    assert(!strcmp(path,expected));
    opens++;observed=bird_read(path);assert(observed);return observed;
}
static char *line_fixture(char *s,int size,FILE *file){
    assert(file==observed);lines++;return fgets(s,size,file);
}
static int close_fixture(FILE *file){
    assert(file==observed);closes++;return fclose(file);
}
static struct kit_event idle(int limit,void *data){
    (void)limit;(void)data;return (struct kit_event){KIT_QUIT,0};
}
static bool open_kit(int flags){
    assert(flags==0);kit_opens++;kit_open_inside(idle,NULL);return true;
}
static struct kit_event wait_kit(int timeout);
static void close_kit(void){kit_closes++;}

#define bird_read read_fixture
#define fgets line_fixture
#define fclose close_fixture
#define kit_open open_kit
#define kit_wait_press wait_kit
#define kit_close close_kit
#define main shortcut_main
#include "../../../apps/shortcuts/shortcuts.c"
#undef main
#undef bird_read
#undef fgets
#undef fclose
#undef kit_open
#undef kit_wait_press
#undef kit_close

static struct kit_event wait_kit(int timeout){
#ifdef BIRD_FIRST_PICTURE
    measure_end();
#endif
    assert(timeout==-1);
    waits++;
    assert(opens==1 && lines==3 && closes==1 && kit_opens==1);
    assert(chosen[0]==KIT_SELECT && chosen[1]==KIT_R1 && !odd);
    assert(list.count==ACTIONS);
    unsigned ink=0;
    for(int y=80;y<400;y++) {
        const uint32_t *row=kit_read_row(y);
        for(int x=50;x<KIT_W-50;x++) ink+=row[x]==KIT_TEXT;
    }
    assert(ink);
#ifdef BIRD_FIRST_PICTURE
    first_picture_capture();
#endif
    return (struct kit_event){KIT_QUIT,0};
}
int main(int argc,char **argv){
#ifdef BIRD_FIRST_PICTURE
    assert(argc==3);
#else
    assert(argc==2);
#endif
    snprintf(expected,sizeof expected,"%s/shortcuts",argv[1]);
    assert(!setenv("BIRD_STATE",argv[1],1));
#ifdef BIRD_FIRST_PICTURE
    first_picture_begin(argv[2]);
#endif
    assert(!shortcut_main());
    assert(waits==1 && kit_closes==1);
#ifndef BIRD_FIRST_PICTURE
    puts("PASS one settings stream, two recorded lines plus EOF, one first-picture wait");
#endif
    return 0;
}
