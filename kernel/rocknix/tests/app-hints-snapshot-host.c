/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Test-only observation of a complete fake-panel commit. */
#include "bird-kit.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>

static void capture(void)
{
    const char *panel=getenv("KIT_FB"), *run=getenv("KIT_RUN");
    assert(panel && run);
    char tmp[PATH_MAX], done[PATH_MAX];
    int a=snprintf(tmp,sizeof(tmp),"%s/centered-hints.tmp",run);
    int b=snprintf(done,sizeof(done),"%s/centered-hints.frame",run);
    assert(a>0 && (size_t)a<sizeof(tmp) && b>0 && (size_t)b<sizeof(done));
    static unsigned char frame[KIT_W*KIT_H*4];
    FILE *in=fopen(panel,"rb");assert(in);
    assert(fread(frame,1,sizeof(frame),in)==sizeof(frame));
    assert(!fclose(in));
    FILE *out=fopen(tmp,"wb");assert(out);
    assert(fwrite(frame,1,sizeof(frame),out)==sizeof(frame));
    assert(!fclose(out));
    /* Readers can observe either the old complete commit or this one. */
    assert(!rename(tmp,done));
}

bool __real_kit_open(int flags);
bool __wrap_kit_open(int flags)
{
    if (!__real_kit_open(flags)) return false;
    kit_on_show(capture);
    return true;
}
