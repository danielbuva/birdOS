#!/usr/bin/env python3
"""Remote access (apps/remote-access) while the handheld has thousands of other
connections: a session counts as connected until it ends, wherever it stands in
the kernel's list, and the idle limit never cuts it off. A real sshd and a real
ssh, in a network of their own. Needs root, namespaces and OpenSSH."""
import fcntl
import os
from pathlib import Path
import re
import resource
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

from host_wait import process_read, process_wait

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC", "clang")
SSHD = os.environ.get("BIRD_TEST_SSHD") or shutil.which("sshd", path="/usr/sbin:/usr/bin")
if (sys.platform != "linux" or os.geteuid() or not SSHD or not shutil.which("ssh")
        or subprocess.run(["unshare", "-mn", "true"], capture_output=True).returncode):
    print("SKIP: remote access needs Linux, root, mount and network namespaces and OpenSSH")
    sys.exit(77)
if "OWN_NETWORK" not in os.environ:  # the crowd must not fill another test's list
    os.environ["OWN_NETWORK"] = "1"
    os.execvp("unshare", ["unshare", "-n", sys.executable, "-B", __file__])

PORT = 2222
IDLE = 3        # seconds, for 30 minutes
PAIRS = 1500    # both ends are on this computer, so twice as many lines
FAR = 65536     # as much of the list as the program once read
passed = 0


def check(what, true):
    global passed
    if not true:
        sys.exit(f"FAIL - {what}")
    passed += 1


def loopback_up():
    with socket.socket() as s:
        fcntl.ioctl(s, 0x8914, struct.pack("16sH14x", b"lo", 1 | 0x40))  # SIOCSIFFLAGS, up and running


def crowd():
    """Other programs' connections. Kept open: dropping the list ends them."""
    _, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, 8192), hard))
    listener = socket.create_server(("127.0.0.2", 8000), backlog=64)
    ends = [listener]
    for _ in range(PAIRS):
        ends.append(socket.create_connection(("127.0.0.2", 8000)))
        ends.append(listener.accept()[0])
    return ends


def place(remote):
    """Where in the list the server's end of this session stands, in bytes."""
    with open("/proc/net/tcp", "rb") as table:
        text = table.read()
    row = re.search(rb"\n *\d+: [0-9A-F]{8}:%04X [0-9A-F]{8}:%04X 01 " % (PORT, remote), text)
    return row.start() if row else -1


class Server:
    def __init__(self, program):
        self.process = subprocess.Popen([program, "serve", "127.0.0.1"], env={**os.environ, "BIRD_HOME": str(HOME)},
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.password = self.line().split("\t")[1]

    def line(self):
        read = process_read(self.process, self.process.stdout.readline, "a line of the server")
        return read.decode().rstrip("\n")

    def says_nothing(self, seconds):
        """A line it says in this time, or the end of its output, is returned."""
        said = select.poll()  # select() stops at 1024 open files
        said.register(self.process.stdout, select.POLLIN)
        return not said.poll(seconds * 1000) or self.line() or "the end"


class Session:
    """ssh that says its own port, repeats what it hears and stays until its input closes."""
    def __init__(self, server, address):
        env = {**os.environ, "SSH_ASKPASS": str(ASKPASS), "SSH_ASKPASS_REQUIRE": "force", "PASSWORD": server.password}
        self.process = subprocess.Popen(
            ["ssh", "-F", "/dev/null", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
             "-o", "LogLevel=ERROR", "-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1",
             "-b", address, "-p", str(PORT), "root@127.0.0.1", "echo $SSH_CLIENT; exec cat"],
            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.port = int(process_read(self.process, self.process.stdout.readline, "a login").split()[1])

    def alive(self):
        self.process.stdin.write(b"still here\n")
        return process_read(self.process, self.process.stdout.readline, "an answer") == b"still here\n"

    def end(self):
        self.process.stdin.close()
        process_wait(self.process, "the end of a session")


def far_session(server, address="127.0.0.1", before=0):
    """The kernel's order is its own, so log in until one stands far down."""
    for _ in range(40):
        session = Session(server, address)
        check("a login is reported", server.line() == "in" and
              server.line() == f"clients\t{before + 1}\t{address}")
        if place(session.port) > FAR:
            return session
        session.end()
        check("and its end too", server.line().startswith(f"clients\t{before}\t"))
    sys.exit("FAIL - no session far down in the list")


WORK = Path(tempfile.mkdtemp(prefix="bird-remote-crowd-"))
HOME = WORK / "home"
HOME.mkdir(mode=0o700)
ASKPASS = WORK / "askpass"
ASKPASS.write_text('#!/bin/sh\nprintf "%s\\n" "$PASSWORD"\n')
ASKPASS.chmod(0o755)
Path("/run/sshd").mkdir(mode=0o755, exist_ok=True)  # Debian's privilege separation folder
server = None
try:
    loopback_up()
    program = str(WORK / "remote")
    done = subprocess.run(
        [CC, "-std=gnu17", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/tools/phone", f"-I{ROOT}/apps/kit",
         f'-DREMOTE_SSHD="{SSHD}"', f'-DREMOTE_KEYGEN="{shutil.which("ssh-keygen")}"', f'-DREMOTE_RUN="{WORK}/run"',
         f'-DREMOTE_LOCK="{WORK}/lock"', f"-DREMOTE_PORT={PORT}", f"-DREMOTE_IDLE={IDLE}",
         f"{ROOT}/apps/remote-access/remote.c", f"{ROOT}/apps/kit/bird-kit.c", f"{ROOT}/apps/kit/qrcodegen.c",
         "-lcrypt", "-o", program], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr)

    others = crowd()
    server = Server(program)
    first = far_session(server)
    # It looks every two seconds. Longer than that and the idle limit together:
    # a session it lost sight of would be told as gone and then cut off.
    said = server.says_nothing(IDLE + 5)
    check(f"a session far down in the list stays connected, not: {said}", said is True)
    check("and is not cut off", server.process.poll() is None and first.alive())

    second = far_session(server, "127.0.0.3", before=1)
    second.end()
    check("of two, only the one that ended is gone", server.line() == "clients\t1\t127.0.0.1")
    check("the other goes on", server.says_nothing(3) is True and first.alive())
    # Another program's connection from the same port number is not the session.
    others.append(socket.create_connection(("127.0.0.2", 8000), source_address=("127.0.0.4", first.port)))
    first.end()
    check("then nobody is connected", server.line() == "clients\t0\t-")
    check("and the idle limit counts from there", process_wait(server.process, "the idle limit") == 6)
finally:
    if server and server.process.poll() is None:
        server.process.stdin.close()
        process_wait(server.process, "the server's end")
    shutil.rmtree(WORK, ignore_errors=True)

print(f"ok - {passed} checks of remote access among {2 * PAIRS} other connections")
