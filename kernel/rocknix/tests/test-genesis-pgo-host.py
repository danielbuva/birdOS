#!/usr/bin/env python3
"""Host checks for the disposable PGO harness; no compiler or guest."""
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT/'tools/a53/check-genesis-pgo.py'
spec = importlib.util.spec_from_file_location('pgo', TOOL)
pgo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pgo)

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    prepared = root/'prepared'
    (prepared/'libretro').mkdir(parents=True)
    (prepared/'libretro/bird-options.h').write_text('ordinary fixture\n')
    (prepared/'Makefile.libretro').write_text('# fixture; never executed\n')
    work = root/'work'
    args = [str(TOOL), '--prepared', str(prepared), '--work', str(work),
            '--source-sha256', hashlib.sha256(pgo.source_manifest(prepared)).hexdigest(),
            '--sysroot', str(root), '--library-path', str(root)]
    for name in ('cc','cxx','ar','ranlib','gcov-dump','readelf','nm','qemu','observer'):
        args.extend(('--'+name, str(Path(sys.executable))))
    with patch.object(sys, 'argv', args), patch.object(pgo, 'main') as stub:
        pgo.cli()
        stub.assert_called_once_with()
    assert pgo.source_manifest(prepared) == pgo.source_manifest(work/'src')
    assert {p.name:pgo.digest(p) for p in (work/'fixtures').iterdir()} == pgo.ROM_SHA
    assert not (work/'profiles').exists() and not (work/'run').exists()
    log = root/'ordinary.log'
    loaded = 'bird-loaded 2 60.00000000 44100.00000000 0\n'
    frames = ''.join(f'bird-frame {n} 1 1 1 {n:x} 1 1 a a a a - -\n' for n in range(120,122))
    log.write_text(loaded+frames+'bird-closed\n')
    assert len(pgo.semantics(log, 2)) == 3
    log.write_text(loaded+frames)
    try:
        pgo.semantics(log, 2)
    except AssertionError:
        pass
    else:
        raise AssertionError('an incomplete run passed')
print('Host: clean source copy, original fixtures, complete ordinary callback log; no build or guest')
