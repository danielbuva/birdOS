#!/usr/bin/env python3
"""bird-boot's faster Brotli (brotli.patch) against the original, on whole and damaged files.

    BROTLI_TGZ=ARCHIVE test-brotli-patch.py [ROUNDS [SEED]]

ARCHIVE is Brotli's v1.1.0 from GitHub, the one build.sh names. Without it the test skips.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

BOOT = Path(__file__).resolve().parents[3] / 'kernel/bird-boot'
SHA = 'e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff'


def run(*command):
    return subprocess.run([str(part) for part in command], check=True, stdout=subprocess.PIPE).stdout.decode()


def main():
    archive = os.environ.get('BROTLI_TGZ')
    missing = [tool for tool in ('gcc', 'ld', 'objcopy', 'patch') if not shutil.which(tool)]
    if not archive or missing or sys.platform != 'linux':
        print('SKIP: ' + ('BROTLI_TGZ is not set' if not archive else f'needs Linux with {" ".join(missing) or "GNU ld"}'))
        return 77
    assert SHA in (BOOT / 'build.sh').read_text()
    assert hashlib.sha256(Path(archive).read_bytes()).hexdigest() == SHA, 'not the v1.1.0 archive'
    with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(os.cpu_count()) as pool:
        work = Path(directory)
        with tarfile.open(archive) as file:
            file.extractall(work, filter='data')
        old, new = work / 'brotli-1.1.0/c', work / 'new'
        shutil.copytree(old, new)
        run('patch', '-d', new, '-p1', '--fuzz=0', '-s', '-i', BOOT / 'brotli.patch')

        def build(name, source, sanitize):
            out = work / f'{name}_{source.stem}.o'
            run('gcc', '-g', '-O2', '-w', *sanitize, '-I', source.parents[1] / 'include', '-c', source, '-o', out)
            return out

        def objects(name, folder, parts, sanitize=()):
            return list(pool.map(lambda file: build(name, file, sanitize),
                                 [file for part in parts for file in sorted((folder / part).glob('*.c'))]))
        decoders = []
        for name, folder in ('a', old), ('b', new):
            whole = work / f'{name}.o'
            run('ld', '-r', '-o', whole, *objects(name, folder, ('common', 'dec'), ('-fsanitize=address',)))
            own = [line.split()[-1] for line in run('nm', '-g', '--defined-only', whole).splitlines()]
            (work / 'names').write_text(''.join(f'{word} {name}_{word}\n' for word in own))
            run('objcopy', f'--redefine-syms={work / "names"}', whole)
            decoders.append(whole)
        program = work / 'brotli-same'
        run('gcc', '-g', '-O2', '-Wall', '-Wextra', '-Werror', '-fsanitize=address', '-I', old / 'include',
            BOOT / 'check/brotli-same.c', *decoders, *objects('e', old, ('common', 'enc')), '-lm', '-o', program)
        rounds, seed = (sys.argv[1:] + ['6000', '1'][len(sys.argv) - 1:])[:2]
        # Its own sources and the compiled code of its encoder: text and machine code.
        result = subprocess.run([program, rounds, seed, *sorted((old / 'enc').glob('*.c')), *sorted(work.glob('e_*.o'))],
                                env={**os.environ, 'ASAN_OPTIONS': 'detect_leaks=0'}, stdout=subprocess.PIPE, text=True)
        print(result.stdout, end='')
        return result.returncode


if __name__ == '__main__':
    sys.exit(main())
