/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What attaching a read-only file on FAT reads from the card, with and without
 * tools/system/loop-read-only.patch. PID 1 of a user-mode Linux 7.0.11 with
 * BLK_DEV_LOOP, VFAT_FS and SQUASHFS built in; ubdb is a FAT32 volume of 128 MB
 * with 1 KB clusters (mkfs.vfat -F32 -s2) that holds p.sqfs, with init.c in it.
 * The root folder needs /proc /sys /dev /m /n. gcc -static -O2 -o init
 * Last run 2026-12-24: 507 KB in 17 reads at "loop" before, none after. */
#define _GNU_SOURCE
#include <stdio.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>
#include <sys/mount.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/reboot.h>
#include <linux/loop.h>
static void st(const char*w){static long r0,s0;long r,a,s;FILE*f=fopen("/sys/block/ubdb/stat","r");fscanf(f,"%ld %ld %ld",&r,&a,&s);fclose(f);printf("%-28s %4ld reads %5ld KB\n",w,r-r0,(s-s0)/2);r0=r;s0=s;}
static void go(const char*opt){struct loop_config c;memset(&c,0,sizeof c);struct stat q;
 int e=mount("/dev/ubdb","/m","vfat",MS_RDONLY,opt);printf("mount %d %s\n",e,opt);st("mount BIRD");
 c.fd=open("/m/p.sqfs",O_RDONLY);readahead(c.fd,0,1<<20);c.info.lo_flags=LO_FLAGS_READ_ONLY|LO_FLAGS_AUTOCLEAR;st("file");
 int l=open("/dev/loop0",O_RDONLY);printf("cfg %d\n",ioctl(l,LOOP_CONFIGURE,&c));st("loop");
 printf("sq %d\n",mount("/dev/loop0","/n","squashfs",MS_RDONLY,0));close(l);close(c.fd);printf("file %d\n",stat("/n/init.c",&q));st("squashfs");
 umount("/n");umount("/m");int d=open("/proc/sys/vm/drop_caches",1);write(d,"3",1);close(d);usleep(200000);st("-");}
int main(void){setvbuf(stdout,0,_IONBF,0);mount("p","/proc","proc",0,0);mount("s","/sys","sysfs",0,0);mount("d","/dev","devtmpfs",0,0);
 go("");go("usefree");puts("GOOD");reboot(RB_POWER_OFF);}
