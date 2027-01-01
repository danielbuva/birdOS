#!/usr/bin/env python3
"""Ordinary small-player eligibility and matched isolated ARM64 work."""
from pathlib import Path
import importlib.util
import os
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
source = (ROOT/"tools/system/bird-run.h").read_text()
start = source.index("static bool small_player(const struct game *g)\n{")
end = source.index("\n}\n", start) + 3
actual = source[start:end]
reference = r"""static bool small_player(const struct game *g)
{
    static const char *const cores[] = { "gambatte", "mgba", "nestopia", "snes9x", "genesis_plus_gx", "gearsystem" };
    bool light = false;
    for (size_t i = 0; i < sizeof(cores) / sizeof(*cores); i++)
        light |= !strcmp(g->tuple->core, cores[i]);
    return native && !g->app && !*g->song && light && !all_extras && !access(DATA "/Bird/dev/small-player", F_OK) &&
           !access(SMALL_PLAYER, X_OK);
}
"""
cores = sorted({line.split()[1] for line in (ROOT/"tools/system/cores.lock").read_text().splitlines()
                if line and not line.startswith("#")} | {"flycast", "parallel_n64"})
cases = [(core,0,0,1,extra) for core in cores for extra in (0,1)]
cases += [(core,app,song,native,0) for core in ("gambatte","parallel_n64")
          for app,song,native in ((1,0,1),(0,1,1),(0,0,0))]
cc = shutil.which("clang") or shutil.which("gcc")
assert cc, "native compiler required"
compiler = shlex.split(os.environ.get("BIRD_Q8_CC",""))
qemu = os.environ.get("BIRD_Q8_QEMU")
spec = importlib.util.spec_from_file_location("trace", ROOT/"tools/cloud/check-launcher-actions.py")
trace = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trace)

with tempfile.TemporaryDirectory(prefix="bird-small-player-") as tmp:
    work = Path(tmp)
    native_bins, guest_bins = [], []
    for name, body in (("old",reference),("new",actual)):
        (work/"small-player-policy.inc").write_text(body+"\n")
        exe = work/name
        flags = ["-O2","-I",work,HERE/"small-player-policy-host.c","-o",exe]
        subprocess.run([cc,*flags],check=True,timeout=60)
        native_bins.append(exe)
        if compiler and qemu:
            assert "clang version 19.1.7" in subprocess.check_output([*compiler,"--version"],text=True)
            assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
            g = work/(name+"-arm64")
            subprocess.run([*compiler,"-static","-fno-pie","-no-pie",*flags[:-1],g],check=True,timeout=60)
            guest_bins.append(g)
    reductions = []
    for case in cases:
        args = list(map(str,case))
        outputs = [subprocess.check_output([exe,*args],timeout=10) for exe in native_bins]
        assert outputs[0] == outputs[1], (case,outputs)
        if guest_bins:
            rows = []
            for exe in guest_bins:
                marks = trace.marker_addresses("nm",exe)
                (count,_),out = trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",exe,*args],marks,env=os.environ)
                assert out == outputs[0], (case,out,outputs)
                rows.append(count)
            assert rows[1] <= rows[0], (case, rows)
            reductions.append(rows[0]-rows[1])
    print(f"PASS {len(cases)} ordinary eligibility and live marker-order comparisons")
    if reductions:
        print(f"ARM64 matched dispatch reduction {min(reductions)}–{max(reductions)} per predicate, sum {sum(reductions)}")
    else:
        print("Host only; matched ARM64 toolkit not selected")
