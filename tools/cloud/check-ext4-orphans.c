/* SPDX-License-Identifier: GPL-2.0-or-later */
/* PID 1 of the test Linux in check-ext4-orphans.py. mode=clean mounts and closes,
 * mode=work deletes open files until the machine is killed. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>
#include <sys/mount.h>
#include <sys/statvfs.h>
#include <sys/reboot.h>
#include <sys/klog.h>
static long sec(void){long r,a,s;FILE*f=fopen("/sys/block/ubdb/stat","r");fscanf(f,"%ld %ld %ld",&r,&a,&s);fclose(f);return s/2;}
int main(void){char c[2000]={0};setvbuf(stdout,0,_IONBF,0);mount("p","/proc","proc",0,0);mount("s","/sys","sysfs",0,0);mount("d","/dev","devtmpfs",0,0);
 int f=open("/proc/cmdline",0);read(f,c,1999);close(f);
 long a=sec();int e=mount("/dev/ubdb","/m","ext4",0,"");long b=sec();struct statvfs v;statvfs("/m",&v);
 printf("MOUNT %d KB %ld FREE %ld INODES %ld\n",e,b-a,(long)v.f_bfree,(long)v.f_ffree);
 {static char k[1<<18];int n=klogctl(3,k,sizeof k-1);for(char*l=strtok(k,"\n");n>0&&l;l=strtok(0,"\n"))if(strstr(l,"orphan")||strstr(l,"truncate")||strstr(l,"EXT4-fs error"))puts(l);}
 if(strstr(c,"mode=work")){static char z[65536];int fd[64];memset(z,1,sizeof z);chdir("/m");
  for(int i=0;;i++){char n[40],n2[40];int k=i%64;if(i>=64)close(fd[k]);sprintf(n,"t%d",k);fd[k]=open(n,O_RDWR|O_CREAT|O_TRUNC,0644);
   for(int j=0;j<=i%9;j++)write(fd[k],z,sizeof z);if(i%5==0)ftruncate(fd[k],5000);
   if(i%3)unlink(n);else{sprintf(n2,"k%d",i%40);rename(n,n2);} if(i%7==0)fsync(fd[k]); if(i==20)puts("RUNNING");}}
 umount("/m");puts("GOOD");sync();reboot(RB_POWER_OFF);}
