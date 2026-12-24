#!/usr/bin/env python3
"""Compile the pinned PPSSPP skip policy in isolation; no game or device."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    raise SystemExit("usage: check-psp-frame-policy.py PINNED_sceDisplay.cpp")
raw = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(raw).hexdigest() != "a204fce0be985fcb41536d7918e8e2de98200778f3a212f5549dc842f7159314":
    raise SystemExit("source differs from PPSSPP afbc66a3 Core/HLE/sceDisplay.cpp")
source = raw.decode("utf-8")


def between(left, right):
    a = source.index(left)
    b = source.index(right, a)
    return source[a:b]


policy = between('\tconst int frameSkipNum = g_Config.iFrameSkip;', '\n\tif (curFrameTime < nextFrameTime && throttle)')
cap = between('\tint maxFrameskip = 8;', '\n\tif (skipFrame) {')
state = between('\tif (skipFrame) {\n\t\t// Tell the emulated GPU to skip the next frame.',
                '\n\t\t// NOTE!! It can happen') + '\n\t}\n'
program = r'''#include <cassert>
#include <cstdio>
struct { int iFrameSkip; } g_Config;
struct { int skipDrawReason; } gstate_c;
constexpr int SKIPDRAW_SKIPFRAME=1;
int numSkippedFrames=0;
bool pending=false;
struct Recorder { bool IsActivePending() { return pending; } } recorder;
struct Debug { Recorder *GetRecorder() { return &recorder; } } debug;
Debug *gpuDebug=&debug;
void policy(bool autoFrameSkip, bool throttle, bool late, bool *skipFrame) {
  *skipFrame = false;
  const bool doFrameSkip = g_Config.iFrameSkip != 0;
  if (!throttle && !doFrameSkip) return;
  double curFrameTime = late ? 2.0 : 0.0, nextFrameTime=1.0;
''' + policy + r'''}
int opportunities(int n, bool automatic, bool late, bool recording=false) {
  numSkippedFrames=0; g_Config.iFrameSkip=n; pending=recording;
  int drawn=0; bool throttle=true;
  for (int i=0;i<120;++i) {
    bool skipFrame=false; policy(automatic, throttle, late, &skipFrame);
''' + cap + state + r'''
    if (!skipFrame) ++drawn;
  }
  return drawn;
}
int main() {
  assert(opportunities(3,false,false)==30);
  assert(opportunities(0,false,false)==120);
  assert(opportunities(2,false,false)==40);
  assert(opportunities(3,true,false)==120);
  assert(opportunities(3,true,true)==30);
  assert(opportunities(3,false,false,true)==120);
  std::puts("120 source-policy opportunities: fixed3=30; fixed0=120; fixed2=40; auto3-on-time=120; auto3-late=30; recorder=120");
}
'''
with tempfile.TemporaryDirectory() as d:
    src, out = Path(d)/"policy.cpp", Path(d)/"policy"
    src.write_text(program)
    subprocess.run([os.environ.get("CXX","c++"), "-std=c++17", "-Wall", "-Wextra",
                    "-Werror", str(src), "-o", str(out)], check=True)
    subprocess.run([str(out)], check=True)
