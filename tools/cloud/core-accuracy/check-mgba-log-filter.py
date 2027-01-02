#!/usr/bin/env python3
"""Pinned mGBA log filtering work on synthetic messages."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    "src/platform/libretro/libretro.c": "abed4cc7c2ade0fbb53c43b713a627f678f678cb",
    "include/mgba/core/log.h": "892a8f2f94f75ff5bb7b9acb04bf973b537b916b",
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
a = p.parse_args()
cc = shutil.which("gcc") or shutil.which("cc")
if not cc or not shutil.which("patch"):
    print("SKIP: mGBA log check needs native C compiler and patch")
    raise SystemExit(77)
prefix = r"""
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define CHECK(c) do { if (!(c)) { fprintf(stderr,"ordinary log comparison failed: %s\n",#c); exit(1); } } while(0)
#define UNUSED(x) (void)(x)
enum retro_log_level {RETRO_LOG_DEBUG, RETRO_LOG_INFO, RETRO_LOG_WARN, RETRO_LOG_ERROR};
struct mLogger {int unused;};
static unsigned formats, outputs, expected_index;
static enum retro_log_level expected_level;
static const char *expected_word;
static const char *mLogCategoryName(int c) { CHECK(c==1); return "fixture"; }
static int mLogCategoryById(const char *id) { CHECK(!strcmp(id,"gba.bios")); return 2; }
static void receiver(enum retro_log_level level,const char *fmt,...) {
    char got[256],want[256]; va_list args;
    va_start(args,fmt);vsnprintf(got,sizeof got,fmt,args);va_end(args);
    snprintf(want,sizeof want,"fixture: %s %u\n",expected_word,expected_index);
    CHECK(level==expected_level && !strcmp(got,want)); outputs++;
}
static void (*logCallback)(enum retro_log_level,const char*,...)=receiver;
static int counted_format(char *out,size_t size,const char *fmt,va_list args) {
    formats++;return vsnprintf(out,size,fmt,args);
}
#define vsnprintf counted_format
"""
main = r"""
#undef vsnprintf
static void log_message(enum mLogLevel level,const char *format,...) {
    va_list args;va_start(args,format);GBARetroLog(NULL,1,level,format,args);va_end(args);
}
int main(void) {
    logCallback=NULL; log_message(mLOG_INFO,"%s %u","ordinary",0u);
    CHECK(formats==0 && outputs==0); logCallback=receiver;
    expected_word="warning";expected_level=RETRO_LOG_WARN;expected_index=0;
    log_message(mLOG_WARN,"%s %u",expected_word,expected_index);
    CHECK(outputs==1);
    formats=outputs=0;
    for(unsigned i=0;i<10000;i++) {
        expected_index=i;expected_word="debug";expected_level=RETRO_LOG_DEBUG;
        log_message(mLOG_DEBUG,"%s %u",expected_word,i);
        expected_word="info";expected_level=RETRO_LOG_INFO;
        log_message(mLOG_INFO,"%s %u",expected_word,i);
    }
#ifdef NDEBUG
    CHECK(outputs==10000);
    printf("release formats=%u output=%u\n",formats,outputs);
    return formats==10000?0:1;
#else
    CHECK(outputs==20000);
    printf("debug formats=%u output=%u\n",formats,outputs);
    return formats==20000?0:1;
#endif
}
"""
with tempfile.TemporaryDirectory(prefix="bird-mgba-log-") as temp:
    work = Path(temp)
    for name, digest in FILES.items():
        data = (a.source / name).read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, name
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def check(release):
        lib = (work / "src/platform/libretro/libretro.c").read_text()
        h = (work / "include/mgba/core/log.h").read_text()
        enum = re.search(r"(?s)enum mLogLevel \{.*?\};", h).group()
        fn = lib[
            lib.index(
                "void GBARetroLog(struct mLogger* logger, int category, enum mLogLevel level, const char* format, va_list args) {"
            ) : lib.index(
                "/* Used only for GB/GBC content */",
                lib.index(
                    "void GBARetroLog(struct mLogger* logger, int category, enum mLogLevel level, const char* format, va_list args) {"
                ),
            )
        ]
        c, exe = work / "probe.c", work / "probe"
        c.write_text(enum + "\n" + prefix + fn + main)
        subprocess.run(
            [cc, "-std=c11", "-O2", *(["-DNDEBUG"] if release else []), str(c), "-o", exe], check=True
        )
        return subprocess.run([exe], capture_output=True, text=True)

    before = [check(i) for i in (True, False)]
    print("before:", *(r.stdout.strip() for r in before))
    assert [r.returncode for r in before] == [1, 0]
    assert before[0].stdout.strip() == "release formats=20000 output=10000"
    with (ROOT / "tools/system/mgba-log-filter.patch").open() as patch:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=work, stdin=patch, check=True)
    after = [check(i) for i in (True, False)]
    print("after: ", *(r.stdout.strip() for r in after))
    assert [r.returncode for r in after] == [0, 0]
    assert after[0].stdout.strip() == "release formats=10000 output=10000"
    assert after[1].stdout == before[1].stdout
