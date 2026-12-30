#!/usr/bin/env python3
"""The actual Files job loop waits for progress threshold or ordinary events."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = shutil.which('gcc') or shutil.which('clang')
if not CC:
    print('SKIP: Files progress wait needs a native C compiler')
    sys.exit(77)
PREFIX = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
enum { KIT_QUIT, KIT_PRESS, KIT_B, KIT_TIME, KIT_POSTED, KIT_BACK, KIT_TEXT };
enum { KIT_W = 720 };
struct kit_event { int type, code; };
static struct { pid_t pid; int in,out; struct pollfd set; bool fresh; unsigned long long done,all; char name[64],question[64],message[64]; } work;
static int64_t now, finish_at, page_at, question_at, answer_at;
static unsigned timeouts, draws, answered;
static int64_t kit_now(void) { return now; }
static pid_t online_spawn(const char *const args[], int *in, int *out) { (void)args; *in=*out=-1; return 1; }
static void kit_watch(struct pollfd *p,int n,void(*ready)(void*),void*d) { (void)p;(void)n;(void)ready;(void)d; }
static void work_ready(void *d) { (void)d; }
static void answer(void) { assert(now==question_at && answer_at>=now); now=answer_at; work.question[0]=0; answered++; }
static void kit_message(const char *a,const char *b) { (void)a;(void)b; assert(0); }
static void kit_page(const char *title) { assert(!strcmp(title,"Synthetic job")); assert(page_at == -1); page_at=now; }
static void kit_help(const char *s) { (void)s; }
static void kit_fill(int a,int b,int c,int d,int e) { (void)a;(void)b;(void)c;(void)d;(void)e; }
static void kit_text_cut(int a,int b,int c,int d,int e,const char*f) { (void)a;(void)b;(void)c;(void)d;(void)e;(void)f; }
static void kit_progress(int a,int b,int c) { (void)a;(void)b;(void)c; draws++; }
static int synthetic_kill(pid_t p,int sig) { (void)p;(void)sig; assert(0); return -1; }
#define kill synthetic_kill
static struct kit_event kit_wait(int limit) {
    int64_t event=finish_at;
    if (question_at>0 && !answered && now<question_at && question_at<event) event=question_at;
    if (limit < 0 || now + limit >= event) {
        now=event;
        if (event==question_at && !answered) work.question[0]='?';
        else work.pid=0;
        return (struct kit_event){ KIT_POSTED,0 };
    }
    now += limit; timeouts++; return (struct kit_event){ KIT_TIME,0 };
}
'''
SUFFIX = r'''
int main(void) {
    unsetenv("BIRD_CHANGED");
    const char *args[] = { "synthetic", NULL };
    const int durations[] = {90,250,550};
    const int expected[] = {0,0,1};
    unsigned correct=0;
    question_at=-1;
    for (unsigned i=0;i<3;i++) {
        now=0; finish_at=durations[i]; page_at=-1; timeouts=draws=answered=0;
        assert(run("Synthetic job", args));
        assert(now == finish_at && draws == (i==2));
        printf("%d ms job: %u timeouts, page at %lld ms\n",durations[i],timeouts,(long long)page_at);
        if(timeouts == expected[i] && page_at == (i==2 ? 301 : -1)) correct++;
    }
    now=0; finish_at=700; page_at=-1; timeouts=draws=answered=0; question_at=150; answer_at=450;
    assert(run("Synthetic job", args));
    assert(now==finish_at && draws==1 && answered==1);
    printf("ordinary question: page at %lld ms after answering at %lld ms\n",(long long)page_at,(long long)answer_at);
    if(page_at==answer_at) correct++;
    fflush(stdout); assert(correct==4); return 0;
}
'''
source = (ROOT/'apps/files/files.c').read_text()
start = source.index('static bool run(const char *title, const char *const argv[])')
end = source.index('/* The marked rows,', start)
with tempfile.TemporaryDirectory(prefix='bird-files-progress-') as name:
    folder=pathlib.Path(name)
    c=folder/'wait.c'; c.write_text(PREFIX+source[start:end]+SUFFIX)
    binary=folder/'wait'
    subprocess.run([CC,'-std=gnu11','-O2',c,'-o',binary],check=True)
    subprocess.run([binary],check=True)
