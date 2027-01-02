#!/usr/bin/env python3
"""Pinned Gearsystem normal setting/count logic; no actual sound or emulator."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    "src/Audio.cpp": "6f0bf06284dd5e65e9dca0dde47d3d61afa84b3e",
    "src/Audio.h": "5ffe8ab4b02ee05abbd12a3db863ffbfe84eda10",
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
a = p.parse_args()
cc = shutil.which("g++") or shutil.which("c++")
if not cc or not shutil.which("patch") or not shutil.which("git"):
    print("SKIP: Gearsystem setting check needs native C++, patch and git")
    raise SystemExit(77)


def extract(text, signature):
    assert text.count(signature) == 1, signature
    at = text.index(signature)
    start = text.index("{", at)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        if text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[at : i + 1] + "\n"
    raise AssertionError(signature)


prefix = r"""
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cassert>
using s16=int16_t; using s32=int32_t; using u8=uint8_t; using std::memset;
#define GS_DISABLE_VGMRECORDER 1
#define GS_AUDIO_BUFFER_SIZE 16
template<class T> bool IsValidPointer(T* p){return p!=nullptr;}
struct Apu { double gain=0.8; void end_frame(unsigned){} bool is_debug_enabled(){return false;} void read_debug_samples(s16*,int,int,int*){} void volume(double x){gain=x;} };
struct Buffer { void end_frame(unsigned){} int read_samples(s16* p,int){p[0]=100;p[1]=200;p[2]=-300;p[3]=400;return 4;} };
struct Fm { bool enabled=true; void Enable(bool b){enabled=b;} void Write(u8,u8){} int EndFrame(s16* p){if(!enabled)return 0; p[0]=3;p[1]=-6;p[2]=8;p[3]=-10;return 4;} };
struct Cartridge { enum {CartridgeJapanSMS=1}; int GetZone(){return 0;} };
class Audio { public:
 Apu apu; Buffer buffer; Fm fm; Cartridge card;
 Apu* m_pApu=&apu; Buffer* m_pBuffer=&buffer; Fm* m_pYM2413=&fm; Cartridge* m_pCartridge=&card;
 bool m_bYM2413Enabled=true,m_bYM2413ForceDisabled=false,m_bYM2413CartridgeNotSupported=false,m_bPSGEnabled=true,m_bMute=false;
 float m_master_volume=1.0f,m_psg_volume=1.0f,m_fm_volume=1.0f;
 unsigned m_ElapsedCycles=0; s16 m_pSampleBuffer[16]{},m_pYM2413Buffer[16]{}; s16* m_pDebugChannelBuffer[4]{}; int m_iDebugChannelSamples[4]{};
 void DisableYM2413(bool); void EndFrame(s16*,int*); bool IsYM2413OutputEnabled() const; void SyncYM2413State(); void YM2413Write(u8,u8);
};
"""
main = r"""
int main(){
 Audio a; s16 out[16]{}; int count=0;
 a.EndFrame(out,&count);
 assert(count==4 && out[0]==103 && out[1]==194 && out[2]==-292 && out[3]==390);
 a.DisableYM2413(true); assert(!a.fm.enabled); a.EndFrame(out,&count);
 bool ordinary=count==4 && out[0]==100 && out[1]==200 && out[2]==-300 && out[3]==400 && a.apu.gain==1.0;
 printf("ordinary disable: count=%d gain=%.1f\n",count,a.apu.gain);
 a.DisableYM2413(false); assert(a.fm.enabled && a.apu.gain==0.8); a.EndFrame(out,&count);
 assert(count==4 && out[0]==103 && out[1]==194 && out[2]==-292 && out[3]==390);
 a.YM2413Write(0xf2,0); assert(!a.fm.enabled && a.apu.gain==1.0);
 a.EndFrame(out,&count); assert(count==4 && out[0]==100 && out[1]==200);
 a.YM2413Write(0xf2,1); assert(a.fm.enabled && a.apu.gain==0.8);
 a.EndFrame(out,&count); assert(count==4 && out[0]==103 && out[1]==194);
#if CURRENT
 for (int bits=0; bits<32; bits++) {
   a.m_bYM2413Enabled=bits&1;
   a.m_bYM2413ForceDisabled=bits&2;
   a.m_bYM2413CartridgeNotSupported=bits&4;
   a.m_bPSGEnabled=bits&8;
   a.fm.enabled=bits&16;
   a.SyncYM2413State();
   bool audible=(bits&7)==1;
   assert(a.fm.enabled==audible && a.apu.gain==(audible && (bits&8)?0.8:1.0));
 }
#endif
 return ordinary?0:1;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-gearsystem-fm-") as temp:
    work = Path(temp)
    for name, digest in FILES.items():
        data = (a.source / name).read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, name
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    # Start with the exact birdOS continuity changes in the build.
    subprocess.run(
        [
            "git",
            "apply",
            "--include=src/Audio.cpp",
            "--include=src/Audio.h",
            ROOT / "tools/system/gearsystem-state.patch",
        ],
        cwd=work,
        check=True,
    )

    def check(fixed):
        src = (work / "src/Audio.cpp").read_text()
        header = (work / "src/Audio.h").read_text()
        sigs = [
            "void Audio::EndFrame(s16* pSampleBuffer, int* pSampleCount)",
            "void Audio::DisableYM2413(bool bDisable)",
        ]
        if fixed:
            sigs = ["bool Audio::IsYM2413OutputEnabled() const", "void Audio::SyncYM2413State()"] + sigs
        c, exe = work / "probe.cpp", work / "probe"
        c.write_text(
            prefix
            + "".join(extract(src, s) for s in sigs)
            + extract(header, "inline void Audio::YM2413Write(u8 port, u8 value)")
            + main
        )
        subprocess.run([cc, f"-DCURRENT={int(fixed)}", "-std=c++11", "-O2", str(c), "-o", exe], check=True)
        return subprocess.run([exe], capture_output=True, text=True)

    sigs = [
        "void Audio::LoadState(std::istream& stream)",
        "void Audio::LoadStateV1(std::istream& stream)",
        "void Audio::SaveContinuity(u8* out)",
        "void Audio::LoadContinuity(",
    ]
    state = [extract((work / "src/Audio.cpp").read_text(), s) for s in sigs]
    before = check(False)
    print("before:", before.stdout.strip())
    assert before.returncode == 1 and before.stdout.strip() == "ordinary disable: count=0 gain=0.8"
    with (ROOT / "tools/system/gearsystem-fm-output.patch").open() as patch:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=work, stdin=patch, check=True)
    for i in range(2):
        gain = "m_pApu->volume((m_bYM2413Enabled && m_bPSGEnabled) ? 0.8 : 1.0);"
        assert state[i].count(gain) == 1
        state[i] = state[i].replace(gain, "SyncYM2413State();")
    assert state == [extract((work / "src/Audio.cpp").read_text(), s) for s in sigs]
    after = check(True)
    print("after: ", after.stdout.strip())
    assert after.returncode == 0 and after.stdout.strip() == "ordinary disable: count=4 gain=1.0"
    print("both load paths reapply the mixer option, saved bytes and continuity methods unchanged")
