#!/usr/bin/env python3
"""Missing systemd facilities skip; a broken control or a test does not."""
import contextlib
import io
import os
import subprocess
import unittest
from unittest.mock import patch

from systemd_fixture import systemd_flags


def result(status=0, stderr=""):
    return subprocess.CompletedProcess([], status, stdout="", stderr=stderr)


class Fixture(unittest.TestCase):
    def probe(self, outcome, loading=None, pkg=False):
        calls = [result()] if pkg else []
        calls.append(outcome)
        if outcome.returncode == 0:
            calls.append(loading or result())
        executables = {"cc": "/fixture/cc", "/fixture/cc": "/fixture/cc"}
        if pkg:
            executables["pkg-config"] = "/fixture/pkg-config"
        with (patch("systemd_fixture.sys.platform", "linux"),
              patch.dict(os.environ, {}, clear=True),
              patch("systemd_fixture.shutil.which", side_effect=executables.get),
              patch("systemd_fixture.subprocess.run", side_effect=calls) as run,
              patch("systemd_fixture.subprocess.check_output",
                    side_effect=['-I"/root space/usr/include"\n',
                                 '-L"/root space/usr/lib" -lsystemd\n'])):
            flags = systemd_flags()
        return flags, run.call_args_list

    def test_control_links_and_runs_with_pkg_config(self):
        flags, calls = self.probe(result(), pkg=True)
        self.assertEqual(flags, ("/fixture/cc", ["-I/root space/usr/include"],
                                 ["-L/root space/usr/lib", "-lsystemd"]))
        self.assertIn("-I/root space/usr/include", calls[1].args[0])
        self.assertEqual(calls[1].args[0][-2:], ["-L/root space/usr/lib", "-lsystemd"])
        self.assertIn("sd_bus_new", calls[1].kwargs["input"])
        self.assertEqual(len(calls), 3)

    def test_default_search_paths_without_pkg_config(self):
        flags, calls = self.probe(result())
        self.assertEqual(flags, ("/fixture/cc", [], ["-lsystemd"]))
        self.assertEqual(len(calls), 2)

    def test_missing_header_or_library_is_77(self):
        for diagnostic in (
            "<stdin>:2:10: fatal error: systemd/sd-bus.h: No such file or directory",
            "fatal error: 'systemd/sd-bus.h' file not found",
            "/usr/bin/ld: cannot find -lsystemd: No such file or directory",
        ):
            with (self.subTest(diagnostic=diagnostic),
                  contextlib.redirect_stdout(io.StringIO()) as out,
                  self.assertRaises(SystemExit) as stopped):
                self.probe(result(1, diagnostic))
            self.assertEqual(stopped.exception.code, 77)
            self.assertIn(diagnostic, out.getvalue())

    def test_unrelated_compile_failure_is_not_skip(self):
        with (contextlib.redirect_stderr(io.StringIO()) as out,
              self.assertRaises(subprocess.CalledProcessError)):
            self.probe(result(1, "undefined reference to sd_bus_new"))
        self.assertIn("undefined reference", out.getvalue())

    def test_missing_runtime_library_is_77_but_other_failure_is_not(self):
        diagnostic = "systemd-probe: error while loading shared libraries: libsystemd.so.0: cannot open shared object file: No such file or directory"
        with (contextlib.redirect_stdout(io.StringIO()),
              self.assertRaises(SystemExit) as stopped):
            self.probe(result(), result(127, diagnostic))
        self.assertEqual(stopped.exception.code, 77)
        with (contextlib.redirect_stderr(io.StringIO()),
              self.assertRaises(subprocess.CalledProcessError)):
            self.probe(result(), result(1, "control failed"))


if __name__ == "__main__":
    unittest.main()
