#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run exact Vulkan CTS cases independently; save one JSON result per case."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import fcntl
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

CASE = re.compile(r'dEQP-VK\.[A-Za-z0-9_.-]+\Z')


def cases_from(path):
    cases = [line.strip() for line in path.read_text().splitlines()
             if line.strip() and not line.lstrip().startswith('#')]
    if not cases or len(cases) != len(set(cases)) or not all(CASE.fullmatch(c) for c in cases):
        raise ValueError('case list must contain unique, exact dEQP-VK names')
    return cases


def result_from(log, case):
    """Only accept a completed QPA record for the requested case."""
    begin = '#beginTestCaseResult ' + case
    collecting = False
    xml = []
    if not log.is_file():
        return None, 'no QPA log'
    with log.open(encoding='utf-8', errors='replace') as reader:
        for line in reader:
            if line.rstrip() == begin:
                collecting = True
                xml.clear()
            elif collecting and line.rstrip() == '#endTestCaseResult':
                try:
                    root = ET.fromstring(''.join(xml))
                    result = root.find('Result')
                    if root.attrib.get('CasePath') not in (None, case) or result is None:
                        return None, 'incorrect or missing QPA result'
                    status = result.attrib.get('StatusCode')
                    return status, ' '.join(''.join(result.itertext()).split())[:500]
                except ET.ParseError:
                    return None, 'invalid QPA XML'
            elif collecting and line.startswith('#terminateTestCaseResult'):
                return 'Terminated', line.strip()[:500]
            elif collecting:
                xml.append(line)
    return None, 'no completed case result'


def run_case(command, cwd, case, timeout):
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='bird-vk-') as work:
        log = Path(work) / 'case.qpa'
        out = Path(work) / 'output.txt'
        args = command + ['--deqp-case=' + case, '--deqp-log-filename=' + str(log),
                          '--deqp-log-images=disable', '--deqp-log-shader-sources=disable',
                          '--deqp-log-decompiled-spirv=disable', '--deqp-log-compact=disable']
        with out.open('wb') as output:
            proc = subprocess.Popen(args, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                rc = None
            except BaseException:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                raise
        status, detail = result_from(log, case)
        if rc is None:
            status, detail = 'Timeout', f'exceeded {timeout:g} s'
        elif rc < 0:
            status, detail = 'Crash', f'signal {-rc}'
        elif rc != 0:
            if status in (None, 'Pass', 'NotSupported'):
                status, detail = 'ProcessError', f'exit {rc}; QPA: {status}: {detail}'
            else:
                detail = f'exit {rc}; {detail}'
        elif status is None:
            status = 'MissingResult'
        if status not in ('Pass', 'NotSupported'):
            with out.open('rb') as reader:
                reader.seek(max(0, out.stat().st_size - 1000))
                tail = reader.read().decode('utf-8', errors='replace').strip()
            detail = (detail + ' | ' + tail)[:1500]
        return {'case': case, 'status': status, 'detail': detail, 'exit': rc,
                'seconds': round(time.monotonic() - start, 3)}



def run_group(command, cwd, cases, timeout):
    """Optional bounded native CTS batch: isolate every unfinished case.

    Completed, exact QPA records are evidence even if a later case ends the
    process. An incomplete or terminated record is never counted as a pass.
    The official per-case watchdog and independent outer bound prevent a
    stuck batch; the existing isolated path retries only unfinished cases.
    """
    if len(cases) == 1:
        return [run_case(command, cwd, cases[0], timeout)]
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='bird-vk-batch-') as work:
        root = Path(work)
        selection, log, out = root/'cases.txt', root/'batch.qpa', root/'output.txt'
        selection.write_text('\n'.join(cases)+'\n')
        limit = str(math.ceil(timeout))
        args = command + ['--deqp-caselist-file='+str(selection), '--deqp-log-filename='+str(log),
                          '--deqp-log-images=disable', '--deqp-log-shader-sources=disable',
                          '--deqp-log-decompiled-spirv=disable', '--deqp-log-compact=disable',
                          '--deqp-watchdog=enable', '--deqp-watchdog-total-time-limit='+limit,
                          '--deqp-watchdog-interval-time-limit='+limit]
        with out.open('wb') as output:
            proc = subprocess.Popen(args, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                rc = proc.wait(timeout=max(timeout, min(300, timeout*len(cases))))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                rc = None
            except BaseException:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                raise
        elapsed = round(time.monotonic()-started, 3)
        rows = []
        for case in cases:
            status, detail = result_from(log, case)
            if status in (None, 'Terminated'):
                row = run_case(command, cwd, case, timeout)
                row.update(method='isolated-after-batch', batch_previous=detail,
                           batch_exit=rc, batch_seconds=elapsed)
            else:
                row = {'case': case, 'status': status, 'detail': detail,
                       'exit': None, 'seconds': None, 'method': 'batch',
                       'batch_exit': rc, 'batch_seconds': elapsed}
            rows.append(row)
        return rows

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for buf in iter(lambda: f.read(1024 * 1024), b''):
            h.update(buf)
    return h.hexdigest()


def read_done(path, allowed):
    done = {}
    # A power cut may leave an incomplete final record. Only a torn final line
    # may be discarded; corruption of a complete line is never silently skipped.
    if path.exists():
        with path.open('r+b') as f:
            while True:
                offset = f.tell()
                line = f.readline()
                if not line:
                    break
                if not line.endswith(b'\n'):
                    f.truncate(offset)
                    break
                row = json.loads(line)
                case = row['case']
                if case not in allowed or case in done or not isinstance(row['status'], str):
                    raise ValueError('result list does not match cases or has duplicates')
                done[case] = row['status']
    return done


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary', required=True, type=Path)
    ap.add_argument('--cases', required=True, type=Path)
    ap.add_argument('--results', required=True, type=Path)
    ap.add_argument('--cwd', type=Path, help='CTS data root (default: binary directory)')
    ap.add_argument('--timeout', type=float, default=30, help='seconds per individual case')
    ap.add_argument('--prefix', action='append', default=[], help='command prefix token, repeat for each token')
    ap.add_argument('--batch-size', type=int, default=1, help='optional native CTS batch of up to 32 cases; unfinished cases retried independently')
    ap.add_argument('--jobs', type=int, default=1, help='independent guest processes (handheld default: one)')
    ap.add_argument('--driver-label', required=True, help='identify the exact driver tested before resuming')
    ns = ap.parse_args()
    if not 1 <= ns.batch_size <= 32:
        ap.error('batch size must be between 1 and 32')
    if not 1 <= ns.jobs <= 4:
        ap.error('jobs must be between 1 and 4')
    if not 0 < ns.timeout <= 3600:
        ap.error('timeout must be >0 and <=3600')
    binary = ns.binary.resolve(strict=True)
    case_path = ns.cases.resolve(strict=True)
    cwd = (ns.cwd or binary.parent).resolve(strict=True)
    results = ns.results.resolve()
    cases = cases_from(case_path)
    signature = {'binary_sha256': digest(binary), 'case_list_sha256': digest(case_path),
                 'prefix': ns.prefix, 'driver_label': ns.driver_label, 'timeout': ns.timeout}
    meta = results.with_name(results.name + '.meta.json')
    if meta.exists():
        if json.loads(meta.read_text()) != signature:
            ap.error('existing run has different binary, list, driver, prefix or timeout')
    elif results.exists():
        ap.error('existing results have no run metadata')
    else:
        with meta.open('x') as f:
            json.dump(signature, f, sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
    with results.open('a') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done = read_done(results, set(cases))
        pending = [case for case in cases if case not in done]
        # Only the main thread writes the journal, keeping each result atomic
        # at the record boundary. Bound in-flight cases to the requested jobs.
        with ThreadPoolExecutor(max_workers=ns.jobs) as pool:
            groups = [pending[i:i + ns.batch_size] for i in range(0, len(pending), ns.batch_size)]
            for i in range(0, len(groups), ns.jobs):
                futures = [pool.submit(run_group, ns.prefix + [str(binary)], cwd, group, ns.timeout)
                           for group in groups[i:i + ns.jobs]]
                for future in as_completed(futures):
                    for row in future.result():
                        f.write(json.dumps(row, sort_keys=True) + '\n')
                        f.flush()
                        os.fsync(f.fileno())
                        done[row['case']] = row['status']
                        print(row['case'], row['status'], flush=True)
    summary = {s: list(done.values()).count(s) for s in sorted(set(done.values()))}
    # Report batch process failures even if every recovered isolated case passes.
    records = [json.loads(line) for line in results.read_text().splitlines()]
    batch_exceptions = sum('batch_exit' in row and row['batch_exit'] != 0 for row in records)
    print(json.dumps(summary, sort_keys=True))
    if batch_exceptions:
        print('Rows in batches with nonzero exit or timeout:', batch_exceptions)
    return 0 if set(summary) <= {'Pass', 'NotSupported'} and not batch_exceptions else 1


if __name__ == '__main__':
    raise SystemExit(main())
