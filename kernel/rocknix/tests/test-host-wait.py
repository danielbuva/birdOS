#!/usr/bin/env python3
"""Ordinary stream semantics and planted never-ready fixtures."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from host_wait import WaitExpired, process_communicate, process_read, process_wait, read_with_deadline, socket_read_until, wait_until


class Deadlines(unittest.TestCase):
    def child(self, code, *, text=False):
        child = subprocess.Popen([sys.executable, "-u", "-c", code],
                                 stdout=subprocess.PIPE, text=text)
        self.addCleanup(child.stdout.close)
        self.addCleanup(lambda: child.wait(timeout=5))
        self.addCleanup(lambda: child.kill() if child.poll() is None else None)
        return child

    def promptly_fails(self, name, operation):
        start = time.monotonic()
        with self.assertRaisesRegex(WaitExpired, f"waiting for {name} after"):
            operation()
        self.assertLess(time.monotonic() - start, 5)

    def test_buffered_text_lines_and_eof(self):
        child = self.child("print('first\\nsecond'); print('tail', end='')", text=True)
        for expected in ("first\n", "second\n", "tail", ""):
            self.assertEqual(process_read(child, child.stdout.readline, "text line"), expected)
        self.assertEqual(process_wait(child, "text exit"), 0)

    def test_binary_read_to_eof_and_exit_status(self):
        child = self.child("import sys; sys.stdout.buffer.write(b'first\\nsecond'); sys.exit(42)")
        self.assertEqual(process_read(child, child.stdout.readline, "binary line"), b"first\n")
        self.assertEqual(process_read(child, child.stdout.read, "binary EOF"), b"second")
        self.assertEqual(process_wait(child, "binary exit"), 42)

    def test_never_ready_line(self):
        child = self.child("import time; time.sleep(60)")
        self.promptly_fails("never-ready line", lambda: process_read(
            child, child.stdout.readline, "never-ready line", .1))
        self.assertIsNotNone(child.poll())

    def test_partial_line_is_not_ready(self):
        child = self.child("import time; print('partial', end='', flush=True); time.sleep(60)", text=True)
        self.promptly_fails("partial line", lambda: process_read(
            child, child.stdout.readline, "partial line", .1))
        self.assertIsNotNone(child.poll())

    def test_never_exits(self):
        child = self.child("import time; time.sleep(60)")
        self.promptly_fails("child exit", lambda: process_wait(child, "child exit", .1))
        self.assertIsNotNone(child.poll())

    def test_communicate_keeps_output_and_status(self):
        child = self.child("import sys; print('output'); sys.exit(42)", text=True)
        self.assertEqual(process_communicate(child, "child output")[0], "output\n")
        self.assertEqual(child.returncode, 42)

    def test_communicate_never_eof(self):
        child = self.child("import time; print('partial'); time.sleep(60)", text=True)
        self.promptly_fails("child output EOF", lambda: process_communicate(
            child, "child output EOF", .1))
        self.assertIsNotNone(child.poll())

    def test_file_ready_and_never_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "ready"
            marker.touch()
            self.assertTrue(wait_until(marker.exists, "present marker", .1))
            marker.unlink()
            self.promptly_fails("missing marker", lambda: wait_until(
                marker.exists, "missing marker", .1))

    def test_socketpair_wait(self):
        receive, send = socket.socketpair()
        with receive, send:
            send.sendall(b"ready")
            self.assertEqual(read_with_deadline(lambda: receive.recv(5), "socket bytes", 1), b"ready")
            self.promptly_fails("socket bytes", lambda: read_with_deadline(
                lambda: receive.recv(5), "socket bytes", .1, on_timeout=lambda: receive.shutdown(socket.SHUT_RDWR)))

    def test_socket_whole_response_and_excess(self):
        receive, send = socket.socketpair()
        with receive, send:
            receive.settimeout(2)
            send.sendall(b"ready-extra")
            self.assertEqual(socket_read_until(
                receive, lambda data: (len(data) >= 5, bytes(data)),
                "whole response", 1), b"ready-extra")
            self.assertEqual(receive.gettimeout(), 2)

    def test_socket_partial_eof(self):
        receive, send = socket.socketpair()
        with receive, send:
            send.sendall(b"partial")
            send.shutdown(socket.SHUT_WR)
            with self.assertRaisesRegex(AssertionError, "response: socket closed before completion"):
                socket_read_until(receive, lambda data: (False, None), "response", 1)

    def test_socket_whole_deadline_keeps_per_read_limit(self):
        receive, send = socket.socketpair()
        with receive, send:
            receive.settimeout(2)
            send.sendall(b"partial")
            self.promptly_fails("unfinished response", lambda: socket_read_until(
                receive, lambda data: (False, None), "unfinished response", .1))
            self.assertEqual(receive.gettimeout(), 2)


if __name__ == "__main__":
    unittest.main()
