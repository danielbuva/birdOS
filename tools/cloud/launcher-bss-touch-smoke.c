// SPDX-License-Identifier: GPL-2.0-or-later
#include <fcntl.h>
#include <unistd.h>
static volatile unsigned char bytes[128];
__attribute__((used,noinline)) void touch_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((used,noinline)) void touch_end(void){__asm__ volatile("" ::: "memory");}
int main(int argc,char **argv){
    if(argc!=2)return 1;
    int fd=open(argv[1],O_RDONLY), out=open("/dev/null",O_WRONLY);
    if(fd<0||out<0)return 2;
    touch_begin();
    bytes[0]=1;bytes[1]=2;bytes[2]=3;
    unsigned char value=bytes[1];
    if(read(fd,(void *)(bytes+16),7)!=7)return 3;
    if(write(out,(const void *)(bytes+16),7)!=7)return 4;
    touch_end();
    close(fd);close(out);return value!=2;
}
