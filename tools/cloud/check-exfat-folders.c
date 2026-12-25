// SPDX-License-Identifier: GPL-2.0-or-later
/* How much does Linux read to find a name on the data partition?
 *
 * PID 1 of a User-mode Linux with CONFIG_EXFAT_FS, CONFIG_BLK_DEV_UBD and CONFIG_HOSTFS, the
 * source as kernel.sh patches it, once with and once without exfat-folder-pages.patch:
 *   cc -static -O2 -o ROOT/init check-exfat-folders.c          (ROOT with dev proc sys m)
 *   truncate -s 2G card; mkfs.exfat -c 128K card
 *   linux mem=256M ubd0=/dev/null ubd1=card root=/dev/root rootfstype=hostfs rootflags=ROOT rw init=/init
 *   fsck.exfat -n card
 * It ends with GOOD, and both kernels must list the same number of files. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
static void die(const char*w){perror(w);puts("BAD");fflush(stdout);reboot(RB_POWER_OFF);}
static void st(long*r,long*s){FILE*f=fopen("/sys/block/ubdb/stat","r");long a;if(!f||fscanf(f,"%ld %ld %ld",r,&a,s)!=3)die("stat");fclose(f);}
static void drop(void){int f;sync();f=open("/proc/sys/vm/drop_caches",1);write(f,"3",1);close(f);}
static long r0,s0;
static void a(void){drop();st(&r0,&s0);} static void b(const char*n){long r,s;st(&r,&s);printf("%-34s %4ld reads %5ld KB\n",n,r-r0,(s-s0)/2);}
static void file(const char*p){int f=open(p,O_CREAT|O_WRONLY,0644);if(f<0)die(p);write(f,"x",1);close(f);}
int main(void){char p[300];struct stat t;setvbuf(stdout,0,_IONBF,0);
 mount("p","/proc","proc",0,0);mount("s","/sys","sysfs",0,0);mount("d","/dev","devtmpfs",0,0);
 if(mount("/dev/ubdb","/m","exfat",0,"iocharset=utf8"))die("mount");
 mkdir("/m/Bird",0755);mkdir("/m/Bird/runtime",0755);mkdir("/m/Bird/runtime/v0.1.0",0755);file("/m/Bird/runtime/v0.1.0/ROCKNIX-SYSTEM");mkdir("/m/MUOS",0755);mkdir("/m/MUOS/runtime",0755);file("/m/MUOS/runtime/ROCKNIX-STORAGE");
 mkdir("/m/ROMS",0755);mkdir("/m/ROMS/big",0755);mkdir("/m/ROMS/mid",0755);
 for(int i=0;i<3000;i++){snprintf(p,300,"/m/ROMS/big/A game with a rather long name (USA) %04d.zip",i);file(p);}
 for(int i=0;i<120;i++){snprintf(p,300,"/m/ROMS/mid/Some game %04d.zip",i);file(p);}
 umount("/m");drop();
 a();if(mount("/dev/ubdb","/m","exfat",0,"iocharset=utf8"))die("mount2");b("mount");
 a();if(stat("/m/Bird/runtime/v0.1.0/ROCKNIX-SYSTEM",&t))die("s1");b("three small folders");
 a();if(stat("/m/MUOS/runtime/ROCKNIX-STORAGE",&t))die("s2");b("two small folders");
 a();if(!stat("/m/ROMS/mid/none",&t))die("s3");b("120 files, name not there");
 a();if(stat("/m/ROMS/big/A game with a rather long name (USA) 2999.zip",&t))die("s4");b("3000 files, last one");
 a();{DIR*d=opendir("/m/ROMS/big");int n=0;while(readdir(d))n++;closedir(d);b("3000 files listed");printf("listed %d\n",n);}
 a();{DIR*d=opendir("/m/ROMS/mid");int n=0;while(readdir(d))n++;closedir(d);b("120 files listed");printf("listed %d\n",n);}
 for(int i=0;i<3000;i+=2){snprintf(p,300,"/m/ROMS/big/A game with a rather long name (USA) %04d.zip",i);if(unlink(p))die("rm");}
 a();file("/m/ROMS/big/new after holes.sav");b("new file among holes");
 umount("/m");puts("GOOD");reboot(RB_POWER_OFF);}
