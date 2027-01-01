"""Matched ordinary app redraw budget support, using the existing bounded trace runner."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]

def check_guest(at,flags,source,env,scenarios,budget,*,env_invariant=None):
    cc=os.environ.get("BIRD_Q8_CC");qemu=os.environ.get("BIRD_Q8_QEMU")
    if not cc or not qemu:
        print("SKIP: optional matched ARM64 dispatch budget needs BIRD_Q8_CC/BIRD_Q8_QEMU")
        return
    assert "clang version 19.1.7" in subprocess.check_output([*shlex.split(cc),"--version"],text=True)
    assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
    qemu=str(Path(shutil.which(qemu)).resolve())
    spec=importlib.util.spec_from_file_location("action_trace",ROOT/"tools/cloud/check-launcher-actions.py")
    trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
    # Existing callers remain default-only until both alternate budgets are
    # recorded for their actual routes. --measure + BIRD_Q9_SCREEN selects a
    # single calibration build without changing the default recipe.
    sizes = {
        "720x480": (720, 480, "", []),
        "640x480": (640, 480, "-640", [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']),
        "720x720": (720, 720, "-square", [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rgcubexx/bird-device-contract.h"']),
    }
    measure = "--measure" in sys.argv
    only = os.environ.get("BIRD_Q9_SCREEN")
    if only and (only not in sizes or not measure):
        raise ValueError("BIRD_Q9_SCREEN selects a supported screen only with --measure")
    actual_base = None
    for screen, (width, height, suffix, size_flags) in sizes.items():
        sized_budget = budget.with_name(budget.stem + suffix + budget.suffix)
        if (only and screen != only) or (measure and not only and suffix):
            continue
        if not measure and suffix and not sized_budget.is_file():
            continue
        print(f"guest screen={screen}", flush=True)
        measured = check_guest_size(at, flags + size_flags, source, env, scenarios,
                                    sized_budget, cc, qemu, trace, width, height, measure,
                                    env_invariant if not suffix else None)
        if not suffix:
            actual_base = measured
        elif actual_base is not None:
            for kind, count in measured.items():
                if count * 720 * 480 > actual_base[kind] * width * height:
                    print(f"{screen} higher dispatches per pixel: {kind} "
                          f"{count}/{width * height} vs {actual_base[kind]}/{720 * 480}", flush=True)


def check_guest_size(at, flags, source, env, scenarios, budget, cc, qemu, trace, width, height, measure, env_invariant=None):
    # __FILE__ in assertions shifts the alignment of strings used in the
    # measured interval when a checkout moves. Keep the prefix constant.
    guest=at/"guest"
    subprocess.run([*shlex.split(cc),*flags,f"-ffile-prefix-map={ROOT}=.",
                    "-static","-fno-pie","-no-pie",*source,"-o",guest],check=True)
    marks=trace.marker_addresses(os.environ.get("BIRD_Q8_NM","nm"),guest)
    # Argument and environment lengths change stack alignment and hence
    # the paths through libc. Use the fixture's files relative to its own
    # directory. No host settings (including TMPDIR) go into the guest.
    env={key:os.path.relpath(env[key],at) for key in ("KIT_WORDS","KIT_LAYOUT","KIT_LAYOUT_STYLE")}
    env.update(KIT_LANGUAGE="en",TZ="UTC0",LC_ALL="C")
    raw=at/"frame.raw"
    measured={}
    for kind,strict_cut in scenarios:
        rows=[]
        # None measures the same actual route twice, with no invented
        # old implementation or required optimization.
        modes=("new","new") if strict_cut is None else ("old","new")
        for mode in modes:
            args=["./guest",kind,mode,raw.name]
            raw.unlink(missing_ok=True)
            plain=subprocess.run([qemu,*args],capture_output=True,check=True,
                                 timeout=90,env=env,cwd=at)
            pixels=raw.read_bytes()
            assert len(pixels)==width*height*4
            raw.unlink()
            (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",*args],
                                                marks,env=env,cwd=at)
            assert stdout==plain.stdout and raw.read_bytes()==pixels
            rows.append((count,pixels))
        assert rows[0][1]==rows[1][1]
        print(f"{kind}: guest dispatches {rows[0][0]} -> {rows[1][0]}, pixels_sha256={hashlib.sha256(rows[1][1]).hexdigest()}",flush=True)
        if strict_cut is None:
            assert rows[1][0]==rows[0][0]
        elif strict_cut:
            assert rows[1][0]<rows[0][0]
        else:
            assert rows[1][0]<=rows[0][0]
        measured[kind]=rows[1][0]
        if kind == env_invariant:
            # Ordinary unrelated environment bytes can move the fixture argv
            # across alignment boundaries. Do not count harness-only argument
            # decoding as application work. Keep every actual pixel and budget.
            for length in range(16):
                padded={**env,"ORDINARY_PROBE_PAD":"a"*length}
                raw.unlink()
                (count,_),padded_stdout=trace.stream_trace(
                    [qemu,"-one-insn-per-tb","-d","exec,nochain",*args],marks,env=padded,cwd=at)
                assert padded_stdout==plain.stdout and raw.read_bytes()==rows[1][1]
                assert count==rows[1][0], (kind,length,count,rows[1][0])
            print(f"{kind}: exact frame and dispatches across 16 environment lengths",flush=True)
    if not measure:
        expected={key:int(n) for key,n in (line.split("\t") for line in budget.read_text().splitlines() if line and not line.startswith("#"))}
        assert expected.keys()==measured.keys() and all(measured[k]<=expected[k] for k in expected)
    return measured
