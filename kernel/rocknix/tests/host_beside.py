# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a file's unittest cases side by side, for tests that mostly wait for a program.

Every case still runs once, in a process of its own that has the class's setUpClass
behind it. A case that is lost with its process is a failure."""
import io
import multiprocessing
from multiprocessing.connection import wait
import sys
import traceback
import unittest


def cases(suite):
    for test in suite:
        yield from cases(test) if isinstance(test, unittest.TestSuite) else [test]


def work(tests, turn, told):
    stream = unittest.runner._WritelnDecorator(io.StringIO())
    while True:
        with turn.get_lock():
            at, turn.value = turn.value, turn.value + 1
        if at >= len(tests):
            return
        result = unittest.TextTestResult(stream, True, 0)
        tests[at](result)
        text = lambda found: [(str(test), said) for test, said in found]
        told.put((at, result.testsRun, text(result.failures + result.errors)
                  + [(str(test), "unexpected success\n") for test in result.unexpectedSuccesses], text(result.skipped)))


def main(workers=4):
    if len(sys.argv) > 1:  # one case by its name, as usual
        return unittest.main()
    tests = list(cases(unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"])))
    classes = list(dict.fromkeys(type(test) for test in tests))
    failed, skipped, ran = [], [], set()
    try:
        for kind in classes:
            try:
                kind.setUpClass()
            except unittest.SkipTest as reason:
                skipped += [(str(test), str(reason)) for test in tests if type(test) is kind]
                tests = [test for test in tests if type(test) is not kind]
        fork = multiprocessing.get_context("fork")
        turn, told = fork.Value("i", 0), fork.SimpleQueue()
        sys.stdout.flush()
        running = [fork.Process(target=work, args=(tests, turn, told)) for _ in range(min(workers, len(tests)))]
        for process in running:
            process.start()
        ended = {process.sentinel for process in running}
        while ended or not told.empty():
            if told.empty():
                ended.difference_update(wait([*ended, told._reader]))
                continue
            at, count, wrong, left = told.get()
            if count == 1 or left:
                ran.add(at)
            failed += wrong
            skipped += left
        for process in running:
            process.join()
        failed += [(str(test), "its process ended\n") for at, test in enumerate(tests) if at not in ran]
    except Exception:
        failed.append(("the file itself", traceback.format_exc()))
    finally:
        for kind in reversed(classes):
            kind.tearDownClass()
            kind.doClassCleanups()
    for name, said in failed:
        print(f"{'=' * 70}\nFAIL: {name}\n{'-' * 70}\n{said}")
    print(f"Ran {len(ran)} tests")
    print(f"FAILED ({len(failed)})" if failed else f"OK (skipped={len(skipped)})" if skipped else "OK")
    for name, reason in skipped:
        print(f"skipped {name}: {reason}")
    sys.exit(bool(failed))
