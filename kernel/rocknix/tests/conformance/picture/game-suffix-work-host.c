/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Ordinary read-only game-list preparation, directly from Picture's source. */
#define main picture_program_main
#include PICTURE_SOURCE
#undef main
#include <assert.h>
#include <time.h>
#ifdef COUNT
extern unsigned long calls[3], lengths[3];
extern int measuring;
#endif
int main(int argc,char **argv){
    assert(argc==3);int iterations=atoi(argv[2]);assert(iterations>0);
    snprintf(folder_of,sizeof(folder_of),"%s",argv[1]);
    for(int i=0;i<ALL;i++)if(!strcmp(all[i].folder,"GB"))shown[0]=i;
    systems=1;open_row=1;
    read_games();for(int i=0;i<game_count;i++)puts(games[i]);free_games();
    struct timespec a,b;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&a);
#ifdef COUNT
    measuring=1;
#endif
    for(int i=0;i<iterations;i++){read_games();free_games();}
#ifdef COUNT
    measuring=0;
    fprintf(stderr,"CALLS %lu %lu %lu LENGTHS %lu %lu\n",calls[0],calls[1],calls[2],lengths[0],lengths[1]);
#endif
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&b);
    fprintf(stderr,"CPU_NS %lld\n",(long long)(b.tv_sec-a.tv_sec)*1000000000LL+b.tv_nsec-a.tv_nsec);
}
