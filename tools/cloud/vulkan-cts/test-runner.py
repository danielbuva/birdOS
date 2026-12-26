#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Ordinary runner recovery checks, without requiring Vulkan on the host."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RUN = Path(__file__).with_name('run.py')
FAKE = '''#!/usr/bin/env python3
import os, sys, signal, time
arg = next((x.split('=',1)[1] for x in sys.argv if x.startswith('--deqp-case=')), None)
listfile = next((x.split('=',1)[1] for x in sys.argv if x.startswith('--deqp-caselist-file=')), None)
cases = [arg] if arg else open(listfile).read().splitlines()
log = next(x.split('=',1)[1] for x in sys.argv if x.startswith('--deqp-log-filename='))
for case in cases:
    if case.endswith('.crash'): os.kill(os.getpid(), signal.SIGTERM)
    if case.endswith('.hang'): time.sleep(60)
    status = 'NotSupported' if case.endswith('.unsupported') else 'Pass'
    if case.endswith('.missing'): continue
    with open(log,'a') as f:
        f.write('#beginTestCaseResult '+case+'\\n<TestCaseResult CasePath="'+case+'"><Result StatusCode="'+status+'">test</Result></TestCaseResult>\\n#endTestCaseResult\\n')
'''

class Recovery(unittest.TestCase):
    def test_run_resume(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            fake = d/'deqp-vk'; fake.write_text(FAKE); fake.chmod(0o755)
            cases = d/'cases.txt'
            names = ['dEQP-VK.test.'+x for x in ('pass','crash','hang','missing','unsupported','last')]
            cases.write_text('\n'.join(names)+'\n')
            out = d/'res.jsonl'
            args = [sys.executable, str(RUN), '--binary', str(fake), '--cases', str(cases), '--results', str(out), '--timeout', '1', '--driver-label', 'mock']
            first = subprocess.run(args, capture_output=True, timeout=15)
            self.assertEqual(first.returncode, 1, first.stderr)
            original = out.read_bytes()
            self.assertEqual([json.loads(x)['status'] for x in original.splitlines()], ['Pass','Crash','Timeout','MissingResult','NotSupported','Pass'])
            self.assertEqual([json.loads(x)['case'] for x in original.splitlines()], names)
            second = subprocess.run(args, capture_output=True, timeout=5)
            self.assertEqual(second.returncode, 1)
            self.assertEqual(out.read_bytes(), original)
            with out.open('ab') as f: f.write(b'{"case":')
            self.assertEqual(subprocess.run(args, capture_output=True, timeout=5).returncode, 1)
            self.assertEqual(out.read_bytes(), original)
            cases.write_text(cases.read_text()+'dEQP-VK.test.extra\n')
            self.assertEqual(subprocess.run(args, capture_output=True, timeout=5).returncode, 2)
            self.assertEqual(out.read_bytes(), original)

    def test_batched_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            fake = d/'deqp-vk'; fake.write_text(FAKE); fake.chmod(0o755)
            names = ['dEQP-VK.test.'+x for x in ('pass','crash','aftercrash','pass2','hang','last')]
            cases = d/'cases.txt'; cases.write_text('\n'.join(names)+'\n')
            out = d/'res.jsonl'
            args = [sys.executable, str(RUN), '--binary', str(fake), '--cases', str(cases),
                    '--results', str(out), '--timeout','1','--batch-size','3','--driver-label','mock']
            result = subprocess.run(args,capture_output=True,timeout=15)
            self.assertEqual(result.returncode,1,result.stderr)
            original=out.read_bytes()
            rows=[json.loads(x) for x in original.splitlines()]
            self.assertEqual([r['case'] for r in rows],names)
            self.assertEqual([r['status'] for r in rows],['Pass','Crash','Pass','Pass','Timeout','Pass'])
            self.assertEqual([r['method'] for r in rows],['batch','isolated-after-batch','isolated-after-batch','batch','isolated-after-batch','isolated-after-batch'])
            self.assertEqual(subprocess.run(args,capture_output=True,timeout=5).returncode,1)
            self.assertEqual(original,out.read_bytes())

if __name__ == '__main__':
    unittest.main()
