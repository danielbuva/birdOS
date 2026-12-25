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
case = next(x.split('=',1)[1] for x in sys.argv if x.startswith('--deqp-case='))
log = next(x.split('=',1)[1] for x in sys.argv if x.startswith('--deqp-log-filename='))
if case.endswith('.crash'): os.kill(os.getpid(), signal.SIGTERM)
if case.endswith('.hang'): time.sleep(60)
status = 'NotSupported' if case.endswith('.unsupported') else 'Pass'
if case.endswith('.missing'): sys.exit(0)
with open(log,'w') as f:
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

if __name__ == '__main__':
    unittest.main()
