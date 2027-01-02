#!/usr/bin/env python3
"""CA12e: held, changed and released controller inputs in an original VB cartridge."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
DIR = Path(__file__).with_name('conformance')
sys.path.insert(0, str(DIR/'ca12-vb-video'))
import adapter

def load(name, path):
    spec = importlib.util.spec_from_file_location(name,path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

builder = load('input_build', DIR/'ca12-vb-input/build.py')
oracle = load('input_oracle', DIR/'ca12-vb-input/oracle.py')
video_test = load('video_test',Path(__file__).with_name('test-conformance-ca12-vb-video.py'))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-only',action='store_true')
    parser.add_argument('--core',type=Path)
    parser.add_argument('--core-sha256')
    args = parser.parse_args()
    rom = builder.cartridge()
    assert len(rom)==131072
    with tempfile.TemporaryDirectory() as x, tempfile.TemporaryDirectory() as y:
        a,b = Path(x)/'control.vb', Path(y)/'control.vb'
        a.write_bytes(rom)
        b.write_bytes(builder.cartridge())
        assert a.read_bytes()==b.read_bytes()
    expectations = [tuple(oracle.expected_eye(i, buttons) for i in (0,1))
                    for buttons, _ in oracle.CASES]
    assert expectations[0]==expectations[7]==expectations[-1]
    assert expectations[1]==expectations[2]
    assert expectations[5]==expectations[6]
    assert len(set(expectations))==9
    print(f'HOST fixture: 13 ordinary checkpoints; two byte-identical builds {digest(rom)}')
    if args.fixture_only: return 0
    if not args.core:
        print('SKIP native replay: provide authorized local core and exact SHA256')
        return 77
    assert args.core.is_file() and args.core_sha256 and digest(args.core.read_bytes())==args.core_sha256.lower()
    schedule = [(buttons, 8) for buttons, _ in oracle.CASES]
    replays = []
    for _ in range(2):
        samples = adapter.run(args.core,rom,input_schedule=schedule)
        assert len(samples)==len(expectations)
        for case, ((raw,fmt),expected) in enumerate(zip(samples,expectations)):
            for i, values in enumerate(video_test.observed_channels(raw,fmt)):
                levels = [{actual for exp, actual in zip(expected[i],values) if exp==shade} for shade in range(4)]
                if not all(len(group)==1 for group in levels):
                    actual = [j for j in range(14) if values[192*384 + 48 + j*20] > 0]
                    raise AssertionError((case,oracle.CASES[case],i,levels,actual))
                intensity = [next(iter(group)) for group in levels]
                assert intensity[0]==0 and all(a<b for a,b in zip(intensity,intensity[1:]))
        assert samples[0]==samples[7]==samples[-1]
        assert samples[1]==samples[2] and samples[5]==samples[6]
        replays.append(samples)
    assert replays[0]==replays[1]
    print(f'HOST CORE: {len(expectations)*2*2*384*224:,} exact shade placements across two initializations; {len(expectations)} stereo checkpoints each, sequence SHA256 {digest(b"".join(raw for raw,_ in replays[0]))}')
    return 0

if __name__=='__main__':
    sys.exit(main())
