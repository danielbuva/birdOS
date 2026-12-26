#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated Gambatte old-state and new-state continuation controls."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from build import digest
from compare import output_json
from inputs import materialize, CASES, GB_OPTIONS
from observe import observe, rgb_frame

HERE = Path(__file__).resolve().parent


def ram_diagnostic(delay, toggle=False):
    # Original timer-only program: no external BIOS/logo or game material.
    # Disable interrupts, initialize DIV, TMA/TIMA=FF, then record
    # TIMA, DIV, IF and an advancing RAM byte in a loop.
    prefix = bytes([0xf3,0xaf,0xe0,0xff,0xe0,0x0f,0xe0,0x07,0xe0,0x04,
                    0x3e,0xff,0xe0,0x06,0xe0,0x05]) + bytes(delay % 8 if toggle else delay)
    observe_ram = bytes([0x21,0,0xc0,0xf0,5,0x22,0xf0,4,0x22,0xf0,0x0f,0x22,0x34])
    if toggle:
        loop = bytes([0x3e,5,0xe0,7,0xaf,0xe0,7]) + observe_ram + bytes(delay // 8)
        code = prefix + loop + bytes([0x18,(-len(loop)-2)&255])
    else:
        loop = observe_ram[3:] + observe_ram[:3]
        code = prefix + bytes([0x3e,5,0xe0,7])+observe_ram[:3]+loop+bytes([0x18,(-len(loop)-2)&255])
    rom = bytearray(32768)
    rom[0x100:0x103] = bytes([0xc3,0x50,0x01])
    rom[0x134:0x13a] = b"TIMER0"
    rom[0x150:0x150+len(code)] = code
    rom[0x14d] = (-sum(rom[0x134:0x14d])-25)&255
    return rom


def state_info(data):
    if data[:2] != b'\0\1':
        raise ValueError("unexpected Gambatte state format")
    i = 5 + int.from_bytes(data[2:5], 'big')
    fields = {}
    while i < len(data):
        end = data.index(b'\0', i)
        key = data[i:end].decode("ascii")
        n = int.from_bytes(data[end+1:end+4], 'big')
        i = end+4
        if key in fields or i+n > len(data):
            raise ValueError("invalid Gambatte state field")
        fields[key] = data[i:i+n]
        i += n
    cc = int.from_bytes(fields["cc"], "big")
    tm = int.from_bytes(fields["tmatime"], "big")
    hram = fields["hram"]
    return dict(cc=cc, tmatime=tm, delta=tm-cc, tima=hram[0x105],
                tma=hram[0x106], tac=hram[0x107],
                ltimaup=int.from_bytes(fields["ltimaup"], "big"),
                ldivup=int.from_bytes(fields["ldivup"], "big"))


def child(core, assets, rom, frames, out, restore=None):
    out.mkdir()
    rows = []
    def checkpoint(frame, data, ram, picture):
        if len(ram) != 8192 or picture is None:
            raise RuntimeError("state review requires actual DMG RAM and a software frame")
        info = state_info(data)
        info.update(frame=frame, ram=hashlib.sha256(ram).hexdigest(),
                    picture=hashlib.sha256(rgb_frame(picture).tobytes()).hexdigest() if picture else None,
                    state=hashlib.sha256(data).hexdigest(), mem0=ram[:4].hex())
        rows.append(info)
        (out / f"{frame:04d}.state").write_bytes(data)
    spec = dict(rom=rom, oracle="state-probe", frames=frames,
                options={**GB_OPTIONS, "gambatte_gb_hwmode":"GB"})
    result = observe(core, spec, assets, out/"picture.png", checkpoint=checkpoint,
                     restore=restore.read_bytes() if restore else None)
    # No author terminal marker for our bounded RAM fixture. Require actual
    # requested software video and options, not a fabricated accuracy PASS.
    if (len(rows) != frames or result.get("runs") != frames
            or result.get("detail") != "no author terminal marker within bounded run"
            or not result.get("picture_sha256") or result.get("options") != spec["options"]):
        raise RuntimeError("state replay did not complete")
    output_json(out/"trace.json", rows)


def run(core, assets, rom, frames, out, restore=None):
    cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--child",
           str(core), str(assets), rom, str(frames), str(out)]
    if restore:
        cmd += [str(restore)]
    subprocess.run(cmd, check=True, timeout=120)
    return json.loads((out/"trace.json").read_text())


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        _, _, core, assets, rom, frames, out, *restore = sys.argv
        child(Path(core), Path(assets), rom, int(frames), Path(out),
              Path(restore[0]) if restore else None)
        return 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--cache", required=True, type=Path)
    p.add_argument("--before", required=True, type=Path)
    p.add_argument("--after", required=True, type=Path)
    a = p.parse_args()
    root = HERE.parents[2]
    out, cache = a.out.resolve(), a.cache.resolve()
    if any(path == root or root in path.parents for path in (out, cache)) or cache == out or out in cache.parents:
        p.error("independent output and cache must be outside the repository")
    out.mkdir()
    assets = out/"assets"
    if materialize(cache, assets, 1, [CASES[0]]):
        raise RuntimeError("could not prepare original DMG author diagnostic")
    for delay, toggle, name in ((0,False,"ordinary"),(1,False,"pending"),(8,True,"toggle")):
        (assets/(name+".gb")).write_bytes(ram_diagnostic(delay,toggle))
    before, after = a.before.resolve(strict=True), a.after.resolve(strict=True)
    report = {}
    for name, rom, bframes, selected in (("ordinary","ordinary.gb",12,1),
                                         ("pending","pending.gb",12,2),
                                         ("motion","dmg-acid2.gb",70,1)):
        baseline = out/("old-"+name)
        rows = run(before,assets,rom,bframes,baseline)
        witness = rows[selected-1]
        if name=="pending" and not (0<witness["delta"]<4 and witness["tima"]==0 and witness["tac"]&4):
            raise RuntimeError("expected old pending reload not observed")
        state = baseline/f"{selected:04d}.state"
        old = run(before,assets,rom,12,out/("old-replay-"+name),state)
        new = run(after,assets,rom,12,out/("new-replay-"+name),state)
        exact = old == new and all((out/("old-replay-"+name)/f"{j:04d}.state").read_bytes()==(out/("new-replay-"+name)/f"{j:04d}.state").read_bytes() for j in range(1,13))
        report[name] = dict(snapshot=digest(state),saved=witness,exact=exact,
                            changing_ram=len({x["ram"] for x in new})>1,
                            changing_pictures=len({x["picture"] for x in new})>1)
    if not report["motion"]["changing_pictures"]:
        raise RuntimeError("no changing author pictures")
    baseline=out/"new-toggle"
    rows=run(after,assets,"toggle.gb",40,baseline)
    selected=next((r["frame"] for r in rows if r["delta"]==-1 and not r["tac"]&4 and r["frame"]+12<=40),None)
    if selected is None:
        raise RuntimeError("disabled reload window not observed")
    state=baseline/f"{selected:04d}.state"
    replay=run(after,assets,"toggle.gb",12,out/"new-replay-toggle",state)
    continued=rows[selected:selected+12]
    exact=all({k:v for k,v in x.items() if k!="frame"}=={k:v for k,v in y.items() if k!="frame"} for x,y in zip(continued,replay))
    exact = exact and all((baseline/f"{selected+j:04d}.state").read_bytes()==(out/"new-replay-toggle"/f"{j:04d}.state").read_bytes() for j in range(1,13))
    report["disabled_reload_window"]=dict(snapshot=digest(state),saved=rows[selected-1],exact=exact)
    output_json(out/"summary.json",report)
    print(json.dumps(report,indent=2,sort_keys=True))
    return 0 if all(r["exact"] for r in report.values()) else 2

if __name__=="__main__":
    sys.exit(main())
