// LD_PRELOAD: wall and CPU time per graphics call and thread, one line each 5 s to /run/bird-lab/gl.txt
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <pthread.h>
#include <unistd.h>
#include <fcntl.h>
typedef unsigned long W;
static W ns(int c){struct timespec t;clock_gettime(c,&t);return t.tv_sec*1000000000ul+t.tv_nsec;}
#define L(X) X(glReadPixels) X(glMapBufferRange) X(glUnmapBuffer) X(glFinish) X(glFlush) X(glClientWaitSync) X(glBufferData) X(glBufferSubData) X(glTexSubImage2D) X(glTexImage2D) X(glDrawArrays) X(glDrawElements) X(glDrawElementsBaseVertex) X(glDrawRangeElementsBaseVertex) X(glBlitFramebuffer) X(glCopyTexImage2D) X(glCopyTexSubImage2D) X(glCompileShader) X(glLinkProgram) X(glGetTexImage) X(glBindFramebuffer) X(glClear) X(glTexStorage2D) X(glGenerateMipmap) X(eglSwapBuffers)
enum {
#define X(n) I_##n,
L(X) N
#undef X
};
static const char*name[]={
#define X(n) #n,
L(X)
#undef X
};
static W cnt[N],wall[N],cpu[N],mx[N];
static void*real(const char*n){static void*(*gp)(const char*);if(!gp)gp=dlsym(RTLD_NEXT,"eglGetProcAddress");void*p=dlsym(RTLD_NEXT,n);return p?p:gp?gp(n):0;}
#define X(n) W n(W a,W b,W c,W d,W e,W f,W g,W h,W i,W j){static W(*r)(W,W,W,W,W,W,W,W,W,W);if(!r)r=real(#n);W w=ns(1),u=ns(3);W v=r(a,b,c,d,e,f,g,h,i,j);w=ns(1)-w;u=ns(3)-u;__sync_fetch_and_add(&cnt[I_##n],1);__sync_fetch_and_add(&wall[I_##n],w);__sync_fetch_and_add(&cpu[I_##n],u);if(w>mx[I_##n])mx[I_##n]=w;return v;}
L(X)
#undef X
void*eglGetProcAddress(const char*n){static void*(*r)(const char*);if(!r)r=dlsym(RTLD_NEXT,"eglGetProcAddress");void*p=r(n);if(!p)return p;
#define X(m) if(!strcmp(n,#m))return (void*)m;
L(X)
#undef X
return p;}
static void*rep(void*x){int f=open("/run/bird-lab/gl.txt",O_WRONLY|O_CREAT|O_APPEND|O_CLOEXEC,0644);W t=ns(1);for(;;){sleep(5);char s[4096];int k=0;W q=ns(1);double d=(q-t)/1e9;t=q;
 for(int i=0;i<N;i++){W c=__sync_lock_test_and_set(&cnt[i],0),w=__sync_lock_test_and_set(&wall[i],0),u=__sync_lock_test_and_set(&cpu[i],0),m=__sync_lock_test_and_set(&mx[i],0);if(c)k+=snprintf(s+k,sizeof s-k,"%s n/s=%.0f wall=%.1fms/s cpu=%.1fms/s max=%.1fms; ",name[i],c/d,w/d/1e6,u/d/1e6,m/1e6);}
 s[k++]='\n';if(write(f,s,k)<0){}}return 0;}
__attribute__((constructor))static void ini(void){char b[64]={0};int f=open("/proc/self/comm",O_RDONLY);if(read(f,b,63)<0){}close(f);if(strncmp(b,"retroarch",9))return;pthread_t p;pthread_create(&p,0,rep,0);}
