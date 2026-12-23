/* Disposable ARM64 guest only. Actual bird-init timer-arm function plus
 * authored timing/event workloads; not real birdOS menu or a game. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/timerfd.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define TRACE "/sys/kernel/tracing"
#define MARKER "/run/content-runner-fixture.state"
#define N 4
enum { WAITING, RESTARTING, STOPPING };
static struct {int state;long long deadline;bool ready;} run[N];
static int timerfd;
static bool awaiting_ready(size_t i){return run[i].ready;}
#include "idle-arm-timer.inc"

static void writefile(const char *path,const char *val) {
    int fd=open(path,O_WRONLY|O_CLOEXEC);
    assert(fd>=0);assert(write(fd,val,strlen(val))==(ssize_t)strlen(val));assert(!close(fd));
}
static void make_marker(void){int f=open(MARKER,O_WRONLY|O_CREAT|O_TRUNC,0600);assert(f>=0);assert(!close(f));}
enum kind {DEADLINE, FRAME, INDEX_POLL, WAIT_EVENT, INDEX_5S};
struct worker {pid_t pid;int stop;};
static void child(enum kind kind,int control,int ready){
    const char*names[]={"bird-deadline","light-frame","index-poll","index-event","index-5s"};
    assert(!prctl(PR_SET_NAME,names[kind],0,0,0));
    int fd=-1;struct itimerspec t={0};
    if(kind==FRAME||kind==DEADLINE){
        fd=timerfd_create(CLOCK_MONOTONIC,TFD_CLOEXEC);assert(fd>=0);
        if(kind==DEADLINE){
            timerfd=fd;arm_timer();assert(!timerfd_gettime(fd,&t));assert(!t.it_value.tv_sec&&!t.it_value.tv_nsec);
        }else{
            t.it_value.tv_nsec=t.it_interval.tv_nsec=16666667;
            assert(!timerfd_settime(fd,0,&t,NULL));
        }
    }else if(kind==WAIT_EVENT){
        fd=inotify_init1(IN_CLOEXEC|IN_NONBLOCK);assert(fd>=0);
        assert(inotify_add_watch(fd,"/run",IN_CREATE|IN_DELETE|IN_MOVED_FROM|IN_MOVED_TO)>=0);
        assert(!access(MARKER,F_OK));
    }
    assert(write(ready,"R",1)==1);close(ready);
    for(;;){
        struct pollfd p[2]={{control,POLLIN,0},{fd,POLLIN,0}};
        int timeout=kind==INDEX_POLL?1000:kind==INDEX_5S?5000:-1;
        int res=poll(p,2,timeout);
        if(res<0&&errno==EINTR)continue;
        assert(res>=0);
        if(p[0].revents)break;
        if(kind==WAIT_EVENT&&p[1].revents){
            char events[4096];while(read(fd,events,sizeof events)>0){}
            // Event is only a hint: recheck ordinary marker existence.
            if(access(MARKER,F_OK)&&errno==ENOENT)break;
        }else if((kind==FRAME||kind==DEADLINE)&&p[1].revents){
            uint64_t expirations;assert(read(fd,&expirations,sizeof expirations)==sizeof expirations);
            assert(kind==FRAME&&expirations>0);
        }
    }
    if(fd>=0)close(fd);
    _exit(0);
}
static struct worker spawn(enum kind kind){
    int control[2],ready[2];assert(!pipe(control)&&!pipe(ready));
    pid_t pid=fork();assert(pid>=0);
    if(!pid){close(control[1]);close(ready[0]);child(kind,control[0],ready[1]);}
    close(control[0]);close(ready[1]);char r;assert(read(ready[0],&r,1)==1&&r=='R');close(ready[0]);
    return (struct worker){pid,control[1]};
}
static void stop(struct worker w){
    assert(write(w.stop,"X",1)==1);close(w.stop);int status;assert(waitpid(w.pid,&status,0)==w.pid&&WIFEXITED(status)&&!WEXITSTATUS(status));
}
static void dump_trace(const char*label){
    printf("BIRD_IDLE_TRACE_BEGIN %s\n",label);
    int fd=open(TRACE "/trace",O_RDONLY);assert(fd>=0);
    char buf[8192];ssize_t n;while((n=read(fd,buf,sizeof buf))>0)assert(fwrite(buf,1,n,stdout)==(size_t)n);
    assert(n==0);close(fd);
    printf("BIRD_IDLE_TRACE_END %s\n",label);fflush(stdout);
}
static void window(const char*label,bool light,bool event){
    struct worker idle=spawn(DEADLINE),frame={0},index={0},outer={0};
    if(light){
        make_marker();frame=spawn(FRAME);index=spawn(event?WAIT_EVENT:INDEX_POLL);
        if(!event)outer=spawn(INDEX_5S);
    }
    usleep(200000);
    int clear=open(TRACE "/trace",O_WRONLY|O_TRUNC|O_CLOEXEC);assert(clear>=0&&!close(clear));
    writefile(TRACE "/tracing_on","1");
    sleep(light?6:2);
    writefile(TRACE "/tracing_on","0");
    // Let the gate exit naturally after its marker is removed, outside
    // the measurement. Other workers are cancelled by closing their pipe.
    if(light){assert(!unlink(MARKER));if(event){int status;assert(waitpid(index.pid,&status,0)==index.pid&&WIFEXITED(status)&&!WEXITSTATUS(status));close(index.stop);}else stop(index);
        if(!event)stop(outer);
        stop(frame);
    }
    stop(idle);dump_trace(label);
}
int main(void){
    setvbuf(stdout,NULL,_IOLBF,0);
    assert(!mount("proc","/proc","proc",0,NULL));
    assert(!mount("sysfs","/sys","sysfs",0,NULL));
    assert(!mount("devtmpfs","/dev","devtmpfs",0,NULL));
    assert(!mount("tracefs",TRACE,"tracefs",0,NULL));
    assert(!mount("tmpfs","/run","tmpfs",0,NULL));
    writefile(TRACE "/tracing_on","0");
    writefile(TRACE "/buffer_size_kb","2048");
    writefile(TRACE "/events/sched/sched_wakeup/enable","1");
    writefile(TRACE "/events/timer/hrtimer_expire_entry/enable","1");
    writefile(TRACE "/events/timer/timer_expire_entry/enable","1");
    writefile(TRACE "/events/irq/irq_handler_entry/enable","1");
    window("idle",false,false);
    window("light-poll",true,false);
    window("light-event",true,true);
    puts("BIRD_IDLE_GUEST_OK");sync();reboot(RB_POWER_OFF);
    return 0;
}
