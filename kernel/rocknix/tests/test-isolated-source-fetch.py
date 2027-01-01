#!/usr/bin/env python3
"""AE3/AE7: actual fetch-only CLI with ordinary authored, hash-pinned cached inputs."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
if not shutil.which("bash") or not shutil.which("shasum"):
    print("SKIP: Bash and shasum required")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-isolated-fetch-") as temp:
    at=Path(temp)
    system=at/"project/tools/system"
    ds=at/"project/tools/dsperate"
    system.mkdir(parents=True)
    ds.mkdir(parents=True)
    shutil.copy(ROOT/"tools/system/build.sh",system/"build.sh")
    # No downloads, Docker, production input or real locks. Each tiny original
    # body has its genuine SHA-256, verified by the actual archive() function.
    common=("base-a.tgz","base-b.tgz")
    reader=("reader-a.tgz","reader-b.tgz","reader-c.tgz")
    dsperate=("ds-original.tgz",)
    def fixture(lock,items):
        lines=[]
        for name in items:
            body=("Original fixture for "+name+"\n").encode()
            lines.append(f"{sha256(body).hexdigest()} {name} https://example.invalid/{name}\n")
        lock.write_text("".join(lines))
    fixture(system/"sources",common)
    fixture(system/"reader.sources",reader)
    fixture(ds/"source.lock",dsperate)
    # Guarantee no network/container subprocess may be started by the fixture.
    bin=at/"bin";bin.mkdir()
    for name in ("curl","docker"):
        stop=bin/name
        stop.write_text("#!/bin/sh\necho unexpected fixture subprocess >&2\nexit 99\n")
        stop.chmod(0o755)
    def run(cmd,base=(),providers=()):
        cache=at/(cmd+"-"+str(len(base)))
        (cache/"providers").mkdir(parents=True)
        for name in base:
            (cache/name).write_text("Original fixture for "+name+"\n")
        for name in providers:
            (cache/"providers"/name).write_text("Original fixture for "+name+"\n")
        env={**os.environ,"BIRD_SOURCE_DIR":str(cache),"PATH":str(bin)+os.pathsep+os.environ["PATH"]}
        output=subprocess.check_output(["bash",system/"build.sh",cmd],env=env,text=True,timeout=10)
        expected=[f"providers/{name}: OK" for name in providers] if cmd.startswith("fetch-") else [f"{name}: OK" for name in base]
        assert output.splitlines()==expected,(cmd,output,expected)
    # A full ordinary cache and independent provider-only caches must make
    # exactly the same selected-source verification requests.
    run("fetch-reader",common,reader)
    run("fetch-reader",(),reader)
    run("fetch-dsperate",common,dsperate)
    run("fetch-dsperate",(),dsperate)
    run("check",common)
print("PASS five ordinary fetch/check invocations; selected hashes only, no network or build")
