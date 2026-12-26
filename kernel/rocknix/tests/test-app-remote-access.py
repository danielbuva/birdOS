#!/usr/bin/env python3
"""Remote access (apps/remote-access, docs/REMOTE_ACCESS.md) with a real sshd and
a real ssh: who gets in, what stays unchanged, and that nothing is left when it
is off. Needs root, a mount namespace and OpenSSH."""
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
from host_wait import process_read, process_wait
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # noqa: E402

CC = os.environ.get("CC", "clang")
SSHD = os.environ.get("BIRD_TEST_SSHD") or shutil.which("sshd", path="/usr/sbin:/usr/bin")  # the image has 9.9
if (sys.platform != "linux" or os.geteuid() or not SSHD or not shutil.which("ssh") or not shutil.which("sftp")
        or subprocess.run(["unshare", "-m", "true"], capture_output=True).returncode):
    print("SKIP: remote access needs Linux, root, mount namespaces and OpenSSH")
    sys.exit(77)

passed = 0


def check(what, true):
    global passed
    if not true:
        sys.exit(f"FAIL - {what}")
    passed += 1


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def listening(port):
    with socket.socket() as s:
        s.settimeout(1)
        return not s.connect_ex(("127.0.0.1", port))


def until(what, true, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return check(what, True)
        time.sleep(0.05)
    check(what, False)


apps = []


def running(word):
    found = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            line = (proc / "cmdline").read_bytes()
            state = (proc / "stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            continue
        if word.encode() in line.split(b"\0") and state != "Z":
            found.append(int(proc.name))
    return found


WORK = Path(tempfile.mkdtemp(prefix="bird-remote-"))
if not Path("/run/sshd").exists():  # Debian's privilege separation folder
    Path("/run/sshd").mkdir(mode=0o755)
PORT = free_port()
LOCK = WORK / "state/lock"
LOCK.parent.mkdir()
HOME = WORK / "home"
HOME.mkdir(mode=0o700)
CHANGED = WORK / "changed"
ASKPASS = WORK / "askpass"
ASKPASS.write_text('#!/bin/sh\nprintf "%s\\n" "$PASSWORD"\n')
ASKPASS.chmod(0o755)
PHONE = WORK / "bird-phone"
PHONE.write_text('#!/bin/sh\necho "ready 127.0.0.1 $(cat %s/wifi)"\ncat >/dev/null\ntouch %s/wifi-off\n' % (WORK, WORK))
PHONE.chmod(0o755)
(WORK / "wifi").write_text("locked")


def build(out, idle, *more):
    flags = ["-std=gnu17", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/tools/phone", f"-I{ROOT}/apps/kit",
             f'-DREMOTE_SSHD="{SSHD}"', f'-DREMOTE_KEYGEN="{shutil.which("ssh-keygen")}"',
             f'-DREMOTE_RUN="{WORK}/run"', f'-DREMOTE_LOCK="{LOCK}"', f'-DREMOTE_UNSAVED="{WORK}/unsaved-*"',
             f"-DREMOTE_PORT={PORT}", f"-DREMOTE_IDLE={idle}", f'-DBIRD_PHONE="{PHONE}"', *more]
    sources = [f"{ROOT}/apps/remote-access/remote.c", f"{ROOT}/apps/kit/bird-kit.c", f"{ROOT}/apps/kit/qrcodegen.c"]
    done = subprocess.run([CC, *flags, *sources, "-lcrypt", "-o", str(out)], capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr)


ENV = {**os.environ, "BIRD_HOME": str(HOME), "BIRD_CHANGED": str(CHANGED)}


class Server:
    def __init__(self, program):
        self.process = subprocess.Popen([program, "serve", "127.0.0.1"], env=ENV, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True)
        line = process_read(self.process, self.process.stdout.readline, "remote-access server ready").rstrip("\n").split("\t")
        check("ready", line[0] == "ready" and len(line) == 3)
        self.password, self.fingerprint = line[1:]

    def line(self):
        return process_read(self.process, self.process.stdout.readline, "remote-access server notification").rstrip("\n")

    def end(self):
        self.process.stdin.close()
        return self.process.wait(20)


def client(program, password, *args, user="root", more=(), **options):
    # ssh takes the first of two equal options, so a test's own come first.
    return [program, "-F", "/dev/null", *more, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
            "-o", "LogLevel=ERROR", "-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1", "-o", f"Port={PORT}", f"{user}@127.0.0.1", *args], {
        "env": {**os.environ, "SSH_ASKPASS": str(ASKPASS), "SSH_ASKPASS_REQUIRE": "force", "PASSWORD": password},
        "stdin": subprocess.DEVNULL, "capture_output": True, "text": True, "timeout": 30, **options}


def ssh(password, command, **kwargs):
    argv, options = client("ssh", password, command, **kwargs)
    return subprocess.run(argv, **options)


try:
    program, quick, watched = (str(WORK / name) for name in ("remote", "remote-quick", "remote-watched"))
    build(program, 1800)
    # The same screen, with what its server says written down too.
    tee = WORK / "server"
    tee.write_text('#!/bin/sh\n"%s" "$@" | tee "$KIT_RUN/said"\n' % program)
    tee.chmod(0o755)
    build(watched, 1800, f'-DREMOTE_SERVER="{tee}"')
    build(quick, 2)
    shadow = Path("/etc/shadow").read_bytes()

    check("nothing listens before", not listening(PORT))
    server = Server(program)
    password = server.password
    check("a password to type", len(password) == 9 and password[4] == "-" and
          set(password) <= set("abcdefghijkmnpqrstuvwxyz23456789-"))
    scan = subprocess.run(["ssh-keyscan", "-p", str(PORT), "127.0.0.1"], capture_output=True, text=True).stdout
    shown = subprocess.run(["ssh-keygen", "-lf", "-"], input=scan, capture_output=True, text=True).stdout
    check("the fingerprint on the screen is the server's", server.fingerprint in shown)
    check("the card's shadow file is untouched while on", Path("/etc/shadow").read_bytes() == shadow)
    check("no copy of the password is left in a file", not (WORK / "run/shadow").exists())

    done = ssh(password, "id -u; head -n1 /etc/shadow | cut -c1-8")
    check("the password lets root in", done.returncode == 0 and done.stdout == "0\nroot:$6$\n")
    check("a login is reported", server.line() == "in" and server.line() == "clients\t1\t127.0.0.1")
    check("and its end too", server.line() == "clients\t0\t-")

    (WORK / "sent").write_bytes(os.urandom(300000))
    argv, options = client("sftp", password, more=("-o", "BatchMode=no", "-b", "-"))
    del options["stdin"]
    done = subprocess.run(argv, input=f"put {WORK}/sent {WORK}/kept\nget {WORK}/kept {WORK}/back\n", **options)
    check("files both ways over SFTP", done.returncode == 0 and (WORK / "back").read_bytes() == (WORK / "sent").read_bytes())

    check("another user is refused", ssh(password, "true", user="daemon").returncode == 255)
    keys = ssh(password, "true", more=("-o", "PreferredAuthentications=publickey,keyboard-interactive"))
    check("a password is the only way", keys.returncode == 255 and "(password)" in keys.stderr)
    argv, options = client("ssh", password, more=("-W", f"127.0.0.1:{PORT}"))
    tunnel = subprocess.run(argv, **options)
    check("no tunnel through the handheld", tunnel.returncode != 0 and "SSH-2.0" not in tunnel.stdout)

    # A session that leaves programs behind, one of them in a session of its own.
    argv, options = client("ssh", password, "setsid sleep 3141 </dev/null >/dev/null 2>&1 & exec sleep 2718")
    session = subprocess.Popen(argv, env=options["env"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    until("a session runs", lambda: running("2718") and running("3141"))
    check("the server ends when its input does", server.end() == 0)
    check("nothing listens after", not listening(PORT))
    until("the session ends with it", lambda: session.poll() is not None)
    check("and everything it started", not running("2718") and not running("3141"))
    check("the card's shadow file is untouched after", Path("/etc/shadow").read_bytes() == shadow)

    server = Server(program)
    check("a new password each time", server.password != password)
    check("the old one is worthless", ssh(password, "true").returncode == 255)
    fingerprint = server.fingerprint
    for attempt in range(4):
        # sshd makes one address wait after failures, so each comes from its own.
        ssh("wrong-word", "true", more=("-o", f"BindAddress=127.0.0.{2 + attempt}"))
    check("five wrong passwords shut the door", server.process.wait(20) == 5)
    check("and nothing listens", not listening(PORT))

    (HOME / "host_ed25519").write_bytes(b"torn")
    server = Server(program)
    check("a torn key is made anew", server.fingerprint != fingerprint)
    fingerprint = server.fingerprint
    server.end()
    server = Server(program)
    check("the key is kept", server.fingerprint == fingerprint)
    server.process.send_signal(signal.SIGTERM)
    check("SIGTERM ends it", server.process.wait(20) == 0 and not listening(PORT))

    server = Server(quick)
    started = time.monotonic()
    check("nobody connecting turns it off", server.process.wait(20) == 6 and time.monotonic() - started < 10)

    LOCK.write_text("kids\n")
    done = subprocess.run([program, "serve", "127.0.0.1"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=20)
    check("not while locked", done.returncode == 1 and not done.stdout and not listening(PORT))
    LOCK.unlink()

    # The screen.
    def screen(which=program):
        (WORK / "wifi-off").unlink(missing_ok=True)
        app = App([which], env=ENV)
        apps.append(app)
        time.sleep(0.5)
        check("the screen alone opens nothing", not listening(PORT))
        return app

    app = screen()
    app.press("b")
    check("B at the question leaves", app.process.wait(10) == 0 and not listening(PORT))
    app.end(0)

    def turn_on(which=program):
        app = screen(which)
        app.press("a")
        until("turned on by A", lambda: listening(PORT))
        time.sleep(0.3)
        return app

    app = turn_on()
    app.press("b")
    check("B turns it off and leaves", app.process.wait(10) == 0 and not listening(PORT))
    check("and lets Wi-Fi go", (WORK / "wifi-off").exists())
    check("nobody came, so nothing is read again", not CHANGED.exists())
    app.end(0)

    # A login while the screen is open. The test can't read the password off the
    # panel, so this build writes the server's own lines down as well.
    app = turn_on(watched)
    said = app.run / "said"
    until("the screen shows its password", said.exists)
    time.sleep(0.3)
    shown_password = said.read_text().split("\t")[1]
    argv, options = client("ssh", shown_password, "exec sleep 1618")
    session = subprocess.Popen(argv, env=options["env"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    until("a login through the screen", lambda: running("1618"))
    until("the lists are to be read again", CHANGED.exists)
    time.sleep(0.5)
    if os.environ.get("REMOTE_SHOTS"):
        app.shot(os.environ["REMOTE_SHOTS"] + "/connected.png")
    app.press("b")
    time.sleep(0.5)
    check("B asks first while someone is connected", listening(PORT) and app.process.poll() is None)
    app.press("a")
    check("and then ends it", app.process.wait(10) == 0 and not listening(PORT))
    until("with the session", lambda: session.poll() is not None and not running("1618"))
    app.end(0)

    app = turn_on()
    (app.run / "standby.new").write_text("saved")
    (app.run / "standby.new").rename(app.run / "standby.state")
    until("sleep turns it off", lambda: not listening(PORT))
    until("and Wi-Fi", lambda: (WORK / "wifi-off").exists())
    (app.run / "standby.state").unlink()
    time.sleep(0.3)
    check("waking doesn't turn it on", not listening(PORT))
    app.press("a")
    until("A turns it on again", lambda: listening(PORT))
    time.sleep(0.3)
    LOCK.write_text("kiosk\n")
    until("locking turns it off", lambda: not listening(PORT))
    time.sleep(0.3)
    app.press("a")  # OK on the message
    check("and leaves", app.process.wait(10) == 0)
    app.end(0)
    LOCK.unlink()

    (WORK / "wifi").write_text("open")
    app = screen()
    app.press("a")
    time.sleep(1)
    check("a network without a password is asked about first", not listening(PORT))
    app.press("a")
    until("and then it opens", lambda: listening(PORT))
    time.sleep(0.3)
    app.process.kill()
    process_wait(app.process, "killed remote-access screen exit")
    until("a screen ended by force takes the server with it", lambda: not listening(PORT))
    app.end(0)

    app = screen()
    app.press("a")
    time.sleep(1)
    app.press("b")
    check("B at that question leaves it off", app.process.wait(10) == 0 and not listening(PORT))
    app.end(0)
finally:
    for app in apps:  # after a failure one may still be up
        if app.process.poll() is None:
            app.process.kill()
    shutil.rmtree(WORK, ignore_errors=True)

print(f"ok - {passed} remote access checks")
