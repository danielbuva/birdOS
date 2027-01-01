/* Q6f: actual Notes entry with ordinary original read-only notes and
 * a local in-memory kit. Never enter any edit/phone/worker route. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "../../../apps/kit/bird-kit.h"
#include "first-picture-fixture.h"

static char expected_note[512], expected_lock[512];
static unsigned opens, stats, reads, accesses, closes, waits;
static size_t bytes;
static int note_fd=-1;

static int tracked_open(const char *path,int flags,...){
    assert(!strcmp(path,expected_note) && (flags&O_ACCMODE)==O_RDONLY && !(flags&O_CREAT));
    opens++;note_fd=open(path,flags);assert(note_fd>=0);return note_fd;
}
static int tracked_fstat(int fd,struct stat *info){assert(fd==note_fd);stats++;return fstat(fd,info);}
static ssize_t tracked_read(int fd,void *out,size_t room){
    assert(fd==note_fd);reads++;ssize_t n=read(fd,out,room);if(n>0)bytes+=(size_t)n;return n;
}
static int tracked_close(int fd){assert(fd==note_fd);closes++;return close(fd);}
static int tracked_access(const char *path,int mode){
    assert(!strcmp(path,expected_lock) && mode==F_OK);accesses++;return access(path,mode);
}
#define open tracked_open
#define fstat tracked_fstat
#define read tracked_read
#define close tracked_close
#define access tracked_access
#include "../../../apps/notes/notes.c"
#undef access
#undef close
#undef read
#undef fstat
#undef open

static struct kit_event back_once(int timeout,void *data){
#ifdef BIRD_FIRST_PICTURE
    measure_end();
#endif
    (void)timeout;(void)data;waits++;
    assert(opens==1 && stats==1 && reads==2 && accesses==1 && closes==1);
    assert(notes.count==2 && notes.whole && !notes.locked);
    assert(!strcmp(notes.text[0],"First original note.") && !strcmp(notes.text[1],"Second original note."));
    unsigned ink=0;
    for(int y=80;y<280;y++) {
        const uint32_t *row=kit_read_row(y);
        for(int x=50;x<KIT_W-50;x++) ink+=row[x]==KIT_TEXT;
    }
    assert(ink);
#ifdef BIRD_FIRST_PICTURE
    first_picture_capture();
#endif
    return (struct kit_event){KIT_PRESS,KIT_B};
}
int main(int argc,char **argv){
#ifdef BIRD_FIRST_PICTURE
    assert(argc==3);
#else
    assert(argc==2);
#endif
    snprintf(expected_note,sizeof expected_note,"%s/GB/Original.txt",argv[1]);
    snprintf(expected_lock,sizeof expected_lock,"%s/normal-owner",argv[1]);
    assert(!setenv("BIRD_NOTES",argv[1],1) && !setenv("BIRD_LOCK",expected_lock,1));
#ifdef BIRD_FIRST_PICTURE
    first_picture_begin(argv[2]);
#endif
    kit_open_inside(back_once,NULL);
    assert(notes_open("/storage/roms/GB/Original.gb")==NOTES_TO_MENU);
    assert(waits==1 && bytes==strlen("First original note.\nSecond original note.\n"));
#ifndef BIRD_FIRST_PICTURE
    printf("PASS one file open/fstat/close, two reads (%zu bytes including both notes), one normal owner query, one Back wait\n",bytes);
#endif
    return 0;
}
