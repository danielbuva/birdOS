/* SPDX-License-Identifier: MIT */
/* A DS game now and then stayed black from its start. This holds parts of the start back for
 * a moment. Part of libdrastouch.so. The numbers are in docs/EMULATORS.md, "DS games that
 * stayed black". */
#define _GNU_SOURCE
#include <SDL2/SDL.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdlib.h>
#include <sys/auxv.h>
#include <time.h>
#include "drastic-start.h"

static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static _Thread_local void *starting;

struct job {
    void *(*run)(void *);
    void *arg;
};

__attribute__((constructor)) static void start(void)
{
    Dl_info program;
    if (dladdr((void *)getauxval(AT_ENTRY), &program) && !pthread_mutex_lock(&gate))
        starting = program.dli_fbase;
}

static void *begin(void *data)
{
    struct job job = *(struct job *)data;
    struct timespec end;
    free(data);
    /* Never held for longer than three seconds. */
    clock_gettime(CLOCK_MONOTONIC, &end);
    end.tv_sec += 3;
    if (!pthread_mutex_clocklock(&gate, CLOCK_MONOTONIC, &end))
        pthread_mutex_unlock(&gate);
    return job.run(job.arg);
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attr, void *(*run)(void *), void *arg)
{
    /* Looked up here: another library's constructor can start a thread before ours runs. */
    static _Thread_local int (*next)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
    Dl_info info;
    struct job *job;
    if (!next)
        next = dlsym(RTLD_NEXT, "pthread_create");
    if (!starting || !dladdr((void *)run, &info) || info.dli_fbase != starting ||
        !(job = malloc(sizeof(*job))))
        return next(thread, attr, run, arg);
    *job = (struct job){ run, arg };
    int error = next(thread, attr, begin, job);
    if (error)
        free(job);
    return error;
}

void drastic_open(void)
{
    if (starting) {
        starting = NULL;
        pthread_mutex_unlock(&gate);
    }
}

int SDL_OpenAudio(SDL_AudioSpec *want, SDL_AudioSpec *got)
{
    int (*next)(SDL_AudioSpec *, SDL_AudioSpec *) = dlsym(RTLD_NEXT, "SDL_OpenAudio");
    drastic_open();
    return next(want, got);
}
