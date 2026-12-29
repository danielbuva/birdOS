#!/usr/bin/env python3
"""Host checks for the disposable PGO harness; no compiler or guest."""
import hashlib
import importlib.util
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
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
    root = Path(folder).resolve()  # The CLI resolves its inputs, including a symlink such as /var.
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
    assert pgo.CORE_NAME == 'genesis_plus_gx' and not pgo.COMPARE_LTO
    assert pgo.MARKED_OBSERVE is None and pgo.DISPATCH_PLUGIN is None
    assert pgo.core_make_args(pgo.CORE_NAME) == []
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

    # Gambatte uses its recipe's generated header and explicit source manifest.
    prepared = root/'prepared-gambatte'
    (prepared/'libgambatte/libretro').mkdir(parents=True)
    (prepared/'libgambatte/libretro/bird-options.h').write_text('ordinary fixture\n')
    (prepared/'Makefile.libretro').write_text('# fixture; never executed\n')
    work = root/'work-gambatte'
    args = [str(TOOL), '--core', 'gambatte', '--compare-lto', '--prepared', str(prepared),
            '--work', str(work), '--sysroot', str(root), '--library-path', str(root)]
    for name in ('cc','cxx','ar','ranlib','gcov-dump','readelf','nm','qemu','observer'):
        args.extend(('--'+name, str(Path(sys.executable))))
    # The Genesis manifest default must not authorize this different core.
    with patch.object(sys, 'argv', args), patch.object(pgo, 'main') as stub, redirect_stderr(StringIO()):
        try:
            pgo.cli()
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError('missing Gambatte source digest passed')
        stub.assert_not_called()
    assert not work.exists()
    args.extend(('--source-sha256', hashlib.sha256(pgo.source_manifest(prepared)).hexdigest()))
    marked = root/'marker'
    plugin = root/'plugin.so'
    marked.write_text('separate marked observer; never executed')
    plugin.write_text('fixture plugin; never executed')
    with patch.object(sys, 'argv', args + ['--marked-observer', str(marked)]), \
         patch.object(pgo, 'main') as stub, redirect_stderr(StringIO()):
        try:
            pgo.cli()
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError('unpaired marked observer passed')
        stub.assert_not_called()
    assert not work.exists()
    args.extend(('--marked-observer', str(marked), '--dispatch-plugin', str(plugin)))
    with patch.object(sys, 'argv', args), patch.object(pgo, 'main') as stub:
        pgo.cli()
        stub.assert_called_once_with()
    assert pgo.CORE.name == 'gambatte_libretro.so' and pgo.COMPARE_LTO
    assert pgo.MARKED_OBSERVE == marked and pgo.DISPATCH_PLUGIN == plugin
    assert f'{pgo.digest(marked)} {marked.name}' in (work/'tools.sha256').read_text()
    assert f'{pgo.digest(plugin)} {plugin.name}' in (work/'tools.sha256').read_text()
    assert pgo.source_manifest(prepared) == pgo.source_manifest(work/'src')
    assert {p.name:pgo.digest(p) for p in (work/'fixtures').iterdir()} == pgo.GAMBATTE_SHA
    assert set(pgo.SPEC['train']).isdisjoint(pgo.SPEC['held'])
    assert not (work/'profiles').exists() and not (work/'run').exists()
    revision = next(line.split()[5] for line in (ROOT/'tools/system/cores.lock').read_text().splitlines()
                    if len(line.split()) == 6 and line.split()[1:4] == ['gambatte','gambatte-lr','.'])
    with patch.object(pgo, 'command') as command, patch.object(pgo, 'check_source'):
        pgo.make('fixture', '-flto', '-flto', clean=True)
        argv, _, env, _, _ = command.call_args.args
        assert argv[-3:] == ['platform=unix', f'GIT_VERSION=" {revision[:10]}"', 'clean']
        assert env['CFLAGS'].endswith(' -flto') and env['CXXFLAGS'].endswith(' -flto')
        assert env['LDFLAGS'] == '-flto'

    # Silent authored save fixtures are meaningful only if their actual RAM
    # counters move. Keep strict A/V and input requirements on Frame/Color.
    log.write_text(loaded+frames+'bird-closed\n')
    assert len(pgo.semantics(log, 2, 'av-pad')) == 3
    def counter_log(moving=True):
        return loaded + ''.join(f'bird-frame {n} 0 0 0 0 1 0 0 0 0 0 {120 + i:08x} {120 + i:08x}\n'
                                for n, i in ((120, 0), (121, int(moving)))) + 'bird-closed\n'
    log.write_text(counter_log())
    for workload in ('battery', 'pair'):
        assert len(pgo.semantics(log, 2, workload)) == 3
    for workload, moving in (('battery', False), ('pair', False), ('av-pad', True)):
        log.write_text(counter_log(moving))
        try:
            pgo.semantics(log, 2, workload)
        except AssertionError:
            pass
        else:
            raise AssertionError(f'no meaningful progress for {workload} passed')

    # Mock only QEMU transport, not the existing authored fixtures, marker
    # lookup plumbing, selected row validation, or disposal path construction.
    rows = { (name, 'play'): [loaded.rstrip()] + [
        f'bird-frame {i} 1 {int(i%60<8)} 1 {i:x} 1 1 a a a a - -'
        for i in range(120,360)] for name in pgo.SPEC['held'] }
    tools = pgo.dispatch_tools()
    marks = dict(measure_begin=0x1000, measure_end=0x1008)
    def counted(argv, got_marks, **kwargs):
        assert got_marks == marks and kwargs['parser'] == tools.dispatch_count
        assert kwargs['max_bytes'] == tools.MAX_STDOUT_BYTES and kwargs['max_records'] == 32
        assert argv[-4] == 'play' and argv[-2:] == ['1', 'pulse']
        name, index = argv[-5].name, int(argv[-3])
        arm = argv[-6].stem
        assert name in pgo.SPEC['held'] and index in (120,135)
        assert kwargs['cwd'] == pgo.OUT/'dispatch'/arm/name/str(index)
        assert kwargs['env']['HOME'] == str(kwargs['cwd'])
        assert kwargs['env']['BIRD_CORE_PAD'] == '1'
        assert kwargs['env']['BIRD_CORE_RAM'] == kwargs['env']['BIRD_CORE_SAVE'] == '0'
        reference = rows[(name, 'play')]
        return (123, None), ('\n'.join([reference[0], reference[1+index-120],
                                       'bird-closed'])+'\n').encode()
    with patch.object(pgo, 'dispatch_tools', return_value=tools), \
         patch.object(tools, 'marker_addresses', return_value=marks), \
         patch.object(tools, 'stream_trace', side_effect=counted) as traced, redirect_stdout(StringIO()):
        measured = pgo.dispatch_fixture_checks(('baseline','use','lto'), rows)
        assert traced.call_count == len(measured) == 12
        assert set(measured.values()) == {123}
    # Every subsequent test owns a separate scratch run inside the host fixture.
    for label, response in (
            ('wrong-row', ((123,None), (loaded+frames.splitlines()[0]+'\nbird-closed\n').encode())),
            ('missing-close', ((123,None), (loaded+frames).encode())),
            ('zero-count', ((0,None), b''))):
        with patch.object(pgo, 'OUT', root/label), \
             patch.object(pgo, 'dispatch_tools', return_value=tools), \
             patch.object(tools, 'marker_addresses', return_value=marks), \
             patch.object(tools, 'stream_trace', return_value=response), redirect_stdout(StringIO()):
            try:
                pgo.dispatch_fixture_checks(('baseline',), rows)
            except AssertionError:
                pass
            else:
                raise AssertionError(f'{label} accepted')

    # A matching-clock comparison never edits the emitted state or accepts a
    # different state on a successful bracket. Model ordinary output files,
    # not a real emulator clock or state parser.
    def capture(label, name, mode, count, state, core):
        state.parent.mkdir(parents=True)
        with state.open('xb') as stream:
            stream.write(b'ordinary state')
        return ['ordinary callback']

    with patch.object(pgo, 'observe', side_effect=capture), \
         patch.object(pgo.time, 'time', side_effect=[1.5, 1.5, 2.1, 2.2, 2.2]), \
         patch.object(pgo.time, 'sleep'):
        pgo.clock_matched_state('use', 'held-color.gbc', ['ordinary callback'])

    def different_capture(label, name, mode, count, state, core):
        state.parent.mkdir(parents=True)
        with state.open('xb') as stream:
            stream.write(b'another ordinary state' if core.name == 'different.so' else b'ordinary state')
        return ['ordinary callback']

    with patch.object(pgo, 'observe', side_effect=different_capture), \
         patch.object(pgo.time, 'time', side_effect=[1.5, 1.5, 2.1, 2.2, 2.2]), \
         patch.object(pgo.time, 'sleep'):
        try:
            pgo.clock_matched_state('different', 'held-color.gbc', ['ordinary callback'])
        except AssertionError as e:
            assert 'matched-clock genuine state mismatch' in str(e)
        else:
            raise AssertionError('different clock-matched state passed')

    with patch.object(pgo, 'observe', side_effect=capture) as observed, \
         patch.object(pgo.time, 'time', side_effect=[1.5, 1.5, 2.1, 3.1, 3.1,
                                                     3.5, 3.5, 4.1, 4.2, 4.2]), \
         patch.object(pgo.time, 'sleep'):
        pgo.clock_matched_state('retry', 'held-color.gbc', ['ordinary callback'])
        assert observed.call_count == 4

    with patch.object(pgo, 'observe', side_effect=capture) as observed, \
         patch.object(pgo.time, 'time', side_effect=[1.5, 1.5, 2.1, 3.1, 3.1,
                                                     3.5, 3.5, 4.1, 5.1, 5.1,
                                                     5.5, 5.5, 6.1, 7.1, 7.1]), \
         patch.object(pgo.time, 'sleep'):
        try:
            pgo.clock_matched_state('miss', 'held-color.gbc', ['ordinary callback'])
        except AssertionError as e:
            assert 'state comparison inconclusive' in str(e)
            assert observed.call_count == 6
        else:
            raise AssertionError('unmatched clock bracket accepted')
print('Host: both recipes, clean source copies, original fixtures and meaningful callback witnesses; no build or guest')
