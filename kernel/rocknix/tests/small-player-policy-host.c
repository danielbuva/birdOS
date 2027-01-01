
#define _GNU_SOURCE
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <unistd.h>
#define DATA "/original"
#define SMALL_PLAYER "/original/player"
struct tuple {const char *core;};
struct game {int app; char song[32]; struct tuple *tuple;};
static bool native,all_extras;
static int queries;
__attribute__((noinline)) static int fake_access(const char *path,int mode){
    assert((queries==0 && !strcmp(path,DATA "/Bird/dev/small-player") && mode==F_OK) ||
           (queries==1 && !strcmp(path,SMALL_PLAYER) && mode==X_OK));
    queries++;
    return 0;
}
#define access fake_access
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile(""::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile(""::: "memory");}
#include "small-player-policy.inc"

#undef access
int main(int argc,char **argv){
 assert(argc==6);
 struct tuple t={argv[1]};
 struct game g={.app=atoi(argv[2]),.tuple=&t};
 if(atoi(argv[3]))strcpy(g.song,"music");
 native=atoi(argv[4])!=0;
 all_extras=atoi(argv[5])!=0;
 measure_begin();
 bool b=small_player(&g);
 measure_end();
 printf("%d %d\n",b,queries);
}
