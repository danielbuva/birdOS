#!/usr/bin/env python3
"""Direct ordinary ARM64-user budget lane; no root/device/service tests."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
TESTS=ROOT/"kernel/rocknix/tests"
# Explicit ordinary, self-contained fixtures. SDK-dependent, full-system V4,
# and the currently drifting Notes V3 limits are intentionally separate.
# Their ordinary file acquisition has an independent X4 syscall gate.
V3=("ask","battery","bluetooth-page","browser-overlay","calculator","clock",
    "files","game-menu","games","guide","guide-text","launcher","licenses",
    "moonlight","patches","photos","picture","playtime","playtime-long",
    "profiles","radio","scraper-status","screen","shortcuts","tv",
    "vulkan-text","welcome","wifi-page")
SUITES=tuple(f"test-{s}-first-picture-budgets.py" for s in V3)+(
    "test-launcher-sized-page-budgets.py","test-launcher-sized-library-budgets.py",
    "test-app-first-picture-syscalls.py","test-files-scan-first-picture-budgets.py",
)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path,help="verified extracted toolkit/root")
    p.add_argument("--jobs",type=int,default=2)
    p.add_argument("--only",action="append",choices=SUITES,help="local subset; CI runs the whole list")
    p.add_argument("--logs",type=Path,required=True)
    args=p.parse_args()
    if not 1<=args.jobs<=4:p.error("--jobs must be 1 to 4")
    r=args.root.resolve()
    clang=r/"usr/lib/llvm-19/bin/clang";lld=r/"usr/lib/llvm-19/bin/ld.lld"
    qemu=r/"usr/bin/qemu-aarch64";sysroot=r/"usr/aarch64-linux-gnu"
    gcc=r/"usr/lib/gcc-cross/aarch64-linux-gnu/14"
    compiler=[str(clang),"--target=aarch64-linux-gnu",f"--sysroot={sysroot}",
              f"--gcc-install-dir={gcc}",f"-fuse-ld={lld}"]
    env={"PATH":"/usr/local/bin:/usr/bin:/bin","LC_ALL":"C","LANG":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1",
         "LD_LIBRARY_PATH":f"{r}/usr/lib/x86_64-linux-gnu:{r}/usr/lib/llvm-19/lib",
         "BIRD_Q8_CC":shlex.join(compiler),"BIRD_Q8_QEMU":str(qemu)}
    for exe,version in ((clang,"clang version 19.1.7"),(qemu,"version 10.0.13")):
        actual=subprocess.check_output([exe,"--version"],env=env,text=True)
        if version not in actual:raise SystemExit(f"unmatched tool: {exe}")
    args.logs.mkdir(parents=True,exist_ok=True)
    suites=args.only or SUITES
    def run(name):
        with (args.logs/(name+".log")).open("w") as log:
            try:
                result=subprocess.run([sys.executable,"-B",TESTS/name],cwd=ROOT,env=env,
                                      stdout=log,stderr=subprocess.STDOUT,timeout=1200)
                return name,result.returncode
            except subprocess.TimeoutExpired:
                log.write("\nFAIL: budget suite exceeded its bounded execution time\n")
                return name,124
    results=[]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for future in as_completed([pool.submit(run,name) for name in suites]):
            name,code=future.result()
            results.append((name,code))
            print(f"{'PASS' if code==0 else 'FAIL'} {name} ({code})",flush=True)
    failed=[name for name,code in results if code]
    print(f"{len(results)-len(failed)} passed, {len(failed)} failed (including any skip)")
    return bool(failed)

if __name__=="__main__":
    sys.exit(main())
