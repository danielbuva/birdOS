#!/usr/bin/env python3
"""SSH (apps/remote-access, docs/REMOTE_ACCESS.md) with a real sshd and a real
ssh: the switch and the new password on the screen, who gets in, what follows the
network and the lock, and that nothing is left when it is off. It runs in a
network namespace of its own, where the loopback stands for the Wi-Fi.
Needs root, namespaces, ip and OpenSSH."""
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # noqa: E402

CC = os.environ.get("CC", "clang")
SSHD = os.environ.get("BIRD_TEST_SSHD") or shutil.which("sshd", path="/usr/sbin:/usr/bin")  # the image has 9.9
if (sys.platform != "linux" or os.geteuid() or not SSHD or not shutil.which("ssh") or not shutil.which("sftp") or not shutil.which("ip")
        or subprocess.run(["unshare", "-n", "-m", "true"], capture_output=True).returncode):
    print("SKIP: remote access needs Linux, root, namespaces, ip and OpenSSH")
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


def listening(address="127.0.0.1"):
    with socket.socket() as s:
        s.settimeout(1)
        return not s.connect_ex((address, PORT))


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


# A network of its own, so that the test may take the "Wi-Fi" away.
if not os.environ.get("BIRD_TEST_NETNS"):
    os.execvpe("unshare", ["unshare", "-n", "-m", sys.executable, __file__], {**os.environ, "BIRD_TEST_NETNS": "1"})


def ip(*words):
    subprocess.run(["ip", *words], check=True)


ip("link", "set", "lo", "up")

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
# The network the handheld is on: "aaaa" has a password, "bbbb" has none.
PROFILES = WORK / "profiles"
PROFILES.mkdir()
(PROFILES / "locked").write_text("uuid=aaaa\ntype=wifi\n[wifi-security]\n")
(PROFILES / "open").write_text("uuid=bbbb\ntype=wifi\n")
NETWORK = WORK / "network"
NMCLI = WORK / "nmcli"
NMCLI.write_text('#!/bin/sh\necho "802-11-wireless:$(cat %s)"\n' % NETWORK)
NMCLI.chmod(0o755)
NETWORK.write_text("aaaa")
# bird-scope: "hook wifi" starts the keeper once, "hook stop" ends it.
SCOPE_TEXT = '''#!/usr/bin/env python3
import os, signal, subprocess, sys, time
from pathlib import Path
pid = Path("WORK/keeper.pid")
def alive():
    try:
        return Path("/proc/%d/stat" % int(pid.read_text())).read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, ValueError):
        return False
if sys.argv[1:] == ["hook", "wifi", "remote-access"]:
    if not alive():
        keeper = subprocess.Popen(["WORK/remote", "keep"], start_new_session=True, close_fds=True,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pid.write_text(str(keeper.pid))
elif sys.argv[1:] == ["hook", "stop", "app-remote-access"]:
    if alive():
        os.kill(int(pid.read_text()), signal.SIGTERM)
        while alive():
            time.sleep(0.02)
else:
    sys.exit(2)
'''
SCOPE = WORK / "scope"
SCOPE.write_text(SCOPE_TEXT.replace("WORK", str(WORK)))
SCOPE.chmod(0o755)

flags = ["-std=gnu17", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/tools/phone", f"-I{ROOT}/apps/kit",
         f'-DREMOTE_SSHD="{SSHD}"', f'-DREMOTE_KEYGEN="{shutil.which("ssh-keygen")}"',
         f'-DREMOTE_RUN="{WORK}/run"', f'-DREMOTE_LOCK="{LOCK}"', f"-DREMOTE_PORT={PORT}",
         f'-DREMOTE_SCOPE="{SCOPE}"', f'-DPHONE_NMCLI="{NMCLI}"', f'-DPHONE_PROFILES="{PROFILES}"',
         '-DPHONE_DEVICE="lo"']
sources = [f"{ROOT}/apps/remote-access/remote.c", f"{ROOT}/apps/kit/bird-kit.c", f"{ROOT}/apps/kit/qrcodegen.c"]
program = str(WORK / "remote")
done = subprocess.run([CC, *flags, *sources, "-lcrypt", "-o", program], capture_output=True, text=True)
if done.returncode:
    sys.exit(done.stderr)
ENV = {**os.environ, "BIRD_HOME": str(HOME), "BIRD_CHANGED": str(CHANGED)}


def client(program, password, *args, user="root", address="127.0.0.1", more=(), **options):
    # ssh takes the first of two equal options, so a test's own come first.
    return [program, "-F", "/dev/null", *more, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
            "-o", "LogLevel=ERROR", "-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1", "-o", f"Port={PORT}", f"{user}@{address}", *args], {
        "env": {**os.environ, "SSH_ASKPASS": str(ASKPASS), "SSH_ASKPASS_REQUIRE": "force", "PASSWORD": password},
        "stdin": subprocess.DEVNULL, "capture_output": True, "text": True, "timeout": 30, **options}


def ssh(password, command, **kwargs):
    argv, options = client("ssh", password, command, **kwargs)
    return subprocess.run(argv, **options)


def fingerprint():
    scan = subprocess.run(["ssh-keyscan", "-p", str(PORT), "127.0.0.1"], capture_output=True, text=True).stdout
    return subprocess.run(["ssh-keygen", "-lf", "-"], input=scan, capture_output=True, text=True).stdout.split()[1]


def screen():
    app = App([program], env=ENV)
    apps.append(app)
    time.sleep(0.5)
    return app


def leave(app):
    app.press("b")
    check("B leaves", app.process.wait(10) == 0)
    app.end(0)


def shot(app, name):
    if os.environ.get("REMOTE_SHOTS"):
        app.settle(0.5)
        app.shot(os.environ["REMOTE_SHOTS"] + f"/{name}.png")


def password():
    return (HOME / "password").read_text()


def session(command):
    argv, options = client("ssh", password(), command)
    return subprocess.Popen(argv, env=options["env"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


try:
    shadow = Path("/etc/shadow").read_bytes()

    # Off until a person turns it on.
    app = screen()
    check("opening the screen turns nothing on", not listening() and not (HOME / "on").exists())
    shot(app, "off")
    leave(app)
    done = subprocess.run([program, "keep"], env=ENV, capture_output=True, timeout=20)
    check("nothing is kept while it is off", done.returncode == 1 and not listening())

    app = screen()
    app.press("a")
    until("A turns it on", listening)
    shot(app, "on")
    first = password()
    check("a password to type", len(first) == 9 and first[4] == "-" and
          set(first) <= set("abcdefghijkmnpqrstuvwxyz23456789-"))
    key = fingerprint()
    check("the key and password are private", (HOME / "password").stat().st_mode & 0o77 == 0 and
          (HOME / "host_ed25519").stat().st_mode & 0o77 == 0)
    leave(app)
    time.sleep(0.3)
    check("leaving the screen keeps it on", listening() and (HOME / "on").exists())
    check("the card's shadow file is untouched while on", Path("/etc/shadow").read_bytes() == shadow)
    check("no copy of the password is left in a file", not (WORK / "run/shadow").exists())

    CHANGED.unlink(missing_ok=True)
    done = ssh(first, "id -u; head -n1 /etc/shadow | cut -c1-8")
    check("the password lets root in", done.returncode == 0 and done.stdout == "0\nroot:$6$\n")
    until("the lists are to be read again", CHANGED.exists)
    CHANGED.unlink()
    (WORK / "sent").write_bytes(os.urandom(300000))
    argv, options = client("sftp", first, more=("-o", "BatchMode=no", "-b", "-"))
    del options["stdin"]
    done = subprocess.run(argv, input=f"put {WORK}/sent {WORK}/kept\nget {WORK}/kept {WORK}/back\n", **options)
    check("files both ways over SFTP", done.returncode == 0 and (WORK / "back").read_bytes() == (WORK / "sent").read_bytes())
    check("another user is refused", ssh(first, "true", user="daemon").returncode == 255)
    keys = ssh(first, "true", more=("-o", "PreferredAuthentications=publickey,keyboard-interactive"))
    check("a password is the only way", keys.returncode == 255 and "(password)" in keys.stderr)
    argv, options = client("ssh", first, more=("-W", f"127.0.0.1:{PORT}"))
    tunnel = subprocess.run(argv, **options)
    check("no tunnel through the handheld", tunnel.returncode != 0 and "SSH-2.0" not in tunnel.stdout)

    # The network.
    NETWORK.write_text("bbbb")
    ip("addr", "add", "127.0.0.9/32", "dev", "lo")
    until("not on a network without a password", lambda: not listening())
    ip("addr", "del", "127.0.0.9/32", "dev", "lo")
    NETWORK.write_text("aaaa")
    ip("addr", "add", "127.0.0.9/32", "dev", "lo")
    until("back on one with a password", listening)
    ip("addr", "del", "127.0.0.9/32", "dev", "lo")
    opened = session("exec sleep 2718")
    until("a session runs", lambda: running("2718"))
    ip("addr", "del", "127.0.0.1/8", "dev", "lo")
    until("Wi-Fi gone, the session ends", lambda: not running("2718"))
    opened.kill()
    ip("addr", "add", "127.0.0.5/8", "dev", "lo")
    until("a new address is listened on", lambda: listening("127.0.0.5"))
    check("and only that one", not listening("127.0.0.6"))
    ip("addr", "del", "127.0.0.5/8", "dev", "lo")
    ip("addr", "add", "127.0.0.1/8", "dev", "lo")
    until("and the old one again", listening)

    # The lock.
    LOCK.write_text("kids\n")
    until("locking closes it", lambda: not listening())
    app = screen()
    app.press("a")  # OK on the message
    check("and the screen says so and leaves", app.process.wait(10) == 0 and (HOME / "on").exists())
    app.end(0)
    LOCK.unlink()
    until("unlocking opens it again", listening)

    # A new password.
    app = screen()
    opened = session("exec sleep 1618")
    until("a session runs", lambda: running("1618"))
    app.press("x")
    app.press("b")
    time.sleep(0.3)
    check("B at the question keeps the password", password() == first and running("1618"))
    app.press("x")
    shot(app, "new-password")
    app.press("a")
    until("a new one", lambda: password() != first)
    until("ends who was connected", lambda: not running("1618"))
    until("and listens again", listening)
    check("the old one is worthless", ssh(first, "true").returncode == 255)
    check("the new one works", ssh(password(), "true", more=("-o", "BindAddress=127.0.0.2")).returncode == 0)
    check("the handheld's key stays", fingerprint() == key)

    # Off.
    opened = session("setsid sleep 3141 </dev/null >/dev/null 2>&1 & exec sleep 1414")
    until("a session with a program of its own", lambda: running("1414") and running("3141"))
    app.press("a")
    until("A turns it off", lambda: not listening() and not (HOME / "on").exists())
    until("with the session and all it started", lambda: not running("1414") and not running("3141"))
    check("the card's shadow file is untouched after", Path("/etc/shadow").read_bytes() == shadow)
    leave(app)

    # On again: the same password; a torn key is made anew.
    second = password()
    (HOME / "host_ed25519").write_bytes(b"torn")
    app = screen()
    app.press("a")
    until("on again", listening)
    check("the password is kept", password() == second and ssh(second, "true").returncode == 0)
    check("a torn key is made anew", fingerprint() != key)
    app.press("a")
    until("off", lambda: not listening())
    leave(app)
finally:
    for app in apps:  # after a failure one may still be up
        if app.process.poll() is None:
            app.process.kill()
    try:
        os.kill(int((WORK / "keeper.pid").read_text()), signal.SIGTERM)
        time.sleep(1.5)
    except (OSError, ValueError):
        pass
    shutil.rmtree(WORK, ignore_errors=True)

print(f"ok - {passed} remote access checks")
