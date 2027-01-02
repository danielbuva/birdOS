#!/usr/bin/env python3
"""Pinned Nestopia N163 integer rate check; no sound, music or emulator."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    "source/core/board/NstBoardNamcot163.cpp": "39b6464b794ae7d4b1a9c410d70908f1cc9d13b9",
    "source/core/board/NstBoardNamcot163.hpp": "732d74ba67f28feec7cba3c61d5b524e1cfded69",
    "source/core/NstBase.hpp": "d767acc8a9bc7b1bdfebe7912dab081c32e24a17",
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
a = p.parse_args()
cc = shutil.which("g++") or shutil.which("c++")
if not cc or not shutil.which("patch"):
    print("SKIP: N163 rate check needs native C++ compiler and patch")
    raise SystemExit(77)
prefix = r"""
#include <cstdint>
#include <cstdio>
using uint=unsigned; using qaword=uint64_t;
struct N163 { struct Sound {
    unsigned output=0; uint64_t rate=0, clock_base;
    unsigned sample_rate, master_div, cpu_period;
    enum { EXT_N163=0, DEFAULT_VOLUME=100, SPEED_SHIFT=20 };
    unsigned GetVolume(int){return 100;} bool IsMuted(){return false;}
    uint64_t GetCpuClockBase(){return clock_base;}
    unsigned GetSampleRate(){return sample_rate;}
    unsigned GetCpuClockDivider(){return master_div;}
    unsigned GetCpuClock(){return cpu_period;}
    struct { unsigned resets=0; void Reset(){++resets;} } dcBlocker;
    bool UpdateSettings();
}; };
"""
main = r"""
int main(){ const unsigned hz[]={44100,48000,96000};
 const unsigned cc[]={12,16,15}, div[]={11,8,8};
 const uint64_t base[]={39375000ULL*6,35468950ULL*6,35468950ULL*6};
 const uint64_t expect[3][3]={{11348225,10541918,11244713},{10426181,9685387,10331080},{5213090,4842693,5165540}};
 unsigned good=0,other=0;
 for(unsigned i=0;i<3;++i) for(unsigned j=0;j<3;++j){
    N163::Sound s; s.clock_base=base[j]; s.sample_rate=hz[i]; s.master_div=div[j]; s.cpu_period=cc[j];
    bool ok=s.UpdateSettings();
    good+=s.rate==expect[i][j];
    other+=ok && s.output==68 && s.dcBlocker.resets==1;
    std::printf("%u %u %llu %llu\n",hz[i],j,(unsigned long long)s.rate,(unsigned long long)expect[i][j]);
 }
 std::printf("rate %u/9 settings side effects %u/9\n",good,other);
 return good==9&&other==9?0:1;
}
"""
with tempfile.TemporaryDirectory(prefix="bird-n163-rate-") as temp:
    work = Path(temp)
    for name, digest in FILES.items():
        data = (a.source / name).read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, name
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        # Existing Nestopia release source uses CRLF; normalize the verified
        # scratch copy before the upstream LF patch, just as recipe patches do.
        target.write_bytes(data.replace(b"\r\n", b"\n"))

    def check():
        source = (work / "source/core/board/NstBoardNamcot163.cpp").read_text()
        body = source[
            source.index("bool N163::Sound::UpdateSettings()") : source.index(
                "inline void N163::Sound::SetChannelState"
            )
        ]
        c, exe = work / "probe.cpp", work / "probe"
        c.write_text(prefix + body + main)
        subprocess.run([cc, "-std=c++11", "-O2", "-Wall", "-Wextra", str(c), "-o", exe], check=True)
        return subprocess.run([exe], capture_output=True, text=True)

    before = check()
    print("before:", before.stdout, sep="\n")
    assert before.returncode == 1 and before.stdout.splitlines()[-1] == "rate 3/9 settings side effects 9/9"
    with (ROOT / "tools/system/nestopia-n163-rate.patch").open() as patch:
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], cwd=work, stdin=patch, check=True)
    after = check()
    print("after:", after.stdout, sep="\n")
    assert after.returncode == 0 and after.stdout.splitlines()[-1] == "rate 9/9 settings side effects 9/9"
