#!/usr/bin/env python3
"""bird-phone (docs/TRANSFER.md#wi-fi-for-a-job): Wi-Fi goes on once for any
number of jobs, and off however the last one ends. And a form from the phone."""
import fcntl
import hashlib
import hmac
import http.client
import os
from pathlib import Path

from host_words import words_before
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from host_wait import process_read, process_wait, wait_until

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC", "clang")
sys.path.insert(0, str(ROOT / "apps/kit"))
checks = 0


def check(what, true):
    global checks
    if not true:
        sys.exit(f"FAIL - {what}")
    checks += 1


def until(test, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.02)
    return False


def main():
    words_before("tools/phone/online-words-test.py")
    if sys.platform != "linux":
        print("SKIP: netlink and inotify are Linux's")
        sys.exit(77)
    if not shutil.which(CC):
        print(f"SKIP: no {CC} on this host")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-phone.") as temporary:
        temporary = Path(temporary)
        log, profiles = temporary / "log", temporary / "profiles"
        network, nmcli = temporary / "network.sh", temporary / "nmcli"
        profiles.mkdir()
        log.touch()
        network.write_text(f"""#!/bin/sh
echo $* >>{log}
# The radio, and the mark of a screen that asked for it (docs/WIFI.md).
[ "$1" != start ] || touch {temporary}/radio
[ "$1" != stop ] || [ "$2" = job -a -e {temporary}/held ] || rm -f {temporary}/radio {temporary}/held
[ "$1" = start ] && {{ [ ! -e {temporary}/slow ] || sleep 30; [ ! -e {temporary}/broken ] || exit 69; }}
# A watcher as bird-network.sh's keeper-watch: when the keeper ends it holds
# the watch lock for a moment. It takes no other lock.
# Without the pipe the keeper reads on fd 3, as there.
[ "$1" != start ] || [ "$BIRD_NETWORK_FOR" != keeper ] || setsid flock {temporary}/run/watch sleep 0.05 </dev/null >/dev/null 2>&1 3>&- &
exit 0
""")
        nmcli.write_text("#!/bin/sh\necho 802-11-wireless:11111111-2222\n")
        network.chmod(0o755)
        nmcli.chmod(0o755)
        program = temporary / "bird-phone"
        subprocess.run([sys.executable, ROOT / "tools/phone/make-ask.py", temporary / "ask.generated.h"], check=True, stdout=subprocess.DEVNULL)
        paths = {"BIRD_PHONE": program, "PHONE_RUN": temporary / "run", "PHONE_NETWORK": network,
                 "PHONE_MANAGER": temporary / "manager", "PHONE_NMCLI": nmcli, "PHONE_PROFILES": profiles, "PHONE_DEVICE": "lo",
                 "PHONE_SCOPE": temporary / "scope"}
        built = subprocess.run([CC, "-std=gnu17", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{temporary}", f"-I{ROOT}/tools/phone",
                                f"-I{ROOT}/apps/kit", *(f'-D{k}="{v}"' for k, v in paths.items()), "-DPHONE_PORT=0",
                                ROOT / "tools/phone/bird-phone.c", ROOT / "apps/kit/bird-kit.c", ROOT / "apps/kit/qrcodegen.c",
                                "-o", program], capture_output=True, text=True)
        if built.returncode:
            sys.exit(built.stderr)

        def words():
            return log.read_text().split()

        def job(**more):
            return subprocess.Popen([program, "online"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **more)

        check("no Wi-Fi on this card", process_wait(job(), "no-Wi-Fi job exit") == 69)
        (temporary / "manager").write_text("")
        (temporary / "manager").chmod(0o755)
        check("no saved network", process_wait(job(), "no-saved-network job exit") == 78)
        check("nothing was started for that", words() == [])
        (profiles / "home.nmconnection").write_text("[connection]\nuuid=11111111-2222\ntype=wifi\n[wifi-security]\npsk=x\n")

        # A background job's keeper leaves the job's group (bird-jobs.h).
        away = temporary / "away"
        away.mkdir()
        (away / "cgroup.procs").write_text("")
        outside = job(env=dict(os.environ, BIRD_PHONE_CGROUP=str(away)))
        check("its keeper moved first", outside.stdout.readline().startswith("ready") and (away / "cgroup.procs").read_text() == "0")
        outside.stdin.close()
        outside.wait()
        check("a job's stop says so", until(lambda: words() == ["start", "stop", "job"]))
        time.sleep(0.2)
        log.write_text("")

        # An app ends and a screen takes the radio before the linger is over.
        (temporary / "run" / "linger").write_text("")
        mine = job()
        check("an app of the person's", mine.stdout.readline().startswith("ready"))
        mine.stdin.close()
        mine.wait()
        (temporary / "held").write_text("")
        time.sleep(10)
        check("the screen still has its radio", (temporary / "radio").exists() and words() == ["start", "stop", "job"])
        (temporary / "held").unlink()
        log.write_text("")

        # An app asks just as the last keeper is ending: it gets a keeper of its own.
        for step in range(36):
            ending = job()
            check("ready before the end", process_read(ending, ending.stdout.readline, "ending job ready").startswith("ready"))
            if not step:
                with open(temporary / "run" / "watch", "rb") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        check("the keeper holds the watch lock", False)
                    except BlockingIOError:
                        pass
            ending.stdin.close()
            time.sleep(step % 12 * 0.002)
            following = job()
            check("an app that asks as a keeper ends is answered",
                  process_read(following, following.stdout.readline, "job beside an ending keeper ready").startswith("ready"))
            following.stdin.close()
            process_wait(following, "job beside an ending keeper exit")
            process_wait(ending, "ending job exit")
        check("each of those has its off", until(lambda: words().count("stop") == words().count("start") and words()[-1] == "job"))
        time.sleep(0.2)
        log.write_text("")

        first = job()
        check("ready", process_read(first, first.stdout.readline, "first Wi-Fi job ready") == "ready 127.0.0.1 locked\n")
        second = job()
        check("a second job joins it", process_read(second, second.stdout.readline, "second Wi-Fi job ready") == "ready 127.0.0.1 locked\n" and words() == ["start"])
        first.stdin.close()
        check("the first ends", process_wait(first, "first Wi-Fi job exit") == 0)
        time.sleep(0.2)
        check("Wi-Fi stays for the second", words() == ["start"])
        second.kill()
        process_wait(second, "killed second Wi-Fi job exit")
        check("a killed job lets go too", until(lambda: words() == ["start", "stop", "job"]))
        (profiles / "home.nmconnection").write_text("[connection]\nuuid=11111111-2222\ntype=wifi\n")

        group = subprocess.Popen(["/bin/sh", "-c", f"{program} online & sleep 60"], stdout=subprocess.PIPE, stdin=subprocess.PIPE,
                                 text=True, start_new_session=True)
        check("an open network says so", process_read(group, group.stdout.readline, "open-network group ready", group=True) == "ready 127.0.0.1 open\n")
        os.killpg(group.pid, signal.SIGKILL)
        process_wait(group, "killed open-network group exit", group=True)
        check("killing a whole group turns Wi-Fi off", until(lambda: words() == ["start", "stop", "job"] * 2))

        log.write_text("")
        for _ in range(15):
            quick = job()
            check("on and off in a hurry", process_read(quick, quick.stdout.readline, "rapid Wi-Fi job ready").startswith("ready"))
            quick.stdin.close()
            process_wait(quick, "rapid Wi-Fi job exit")
        check("each on has its off", until(lambda: words().count("stop") == words().count("start") and words()[-1] == "job"))

        log.write_text("")
        (temporary / "slow").touch()
        slow = job()
        wait_until(lambda: words() == ["start"], "slow Wi-Fi job start log")
        slow.stdin.close()
        check("leaving while it connects", process_wait(slow, "canceled slow Wi-Fi job exit") == 0 and until(lambda: words() == ["start", "stop", "job"]))
        (temporary / "slow").unlink()
        time.sleep(0.2)
        log.write_text("")
        (temporary / "broken").touch()
        check("no connection", process_wait(job(), "broken Wi-Fi job exit") == 75 and until(lambda: words() == ["start", "stop", "job"]))
        (temporary / "broken").unlink()

        log.write_text("")
        kept = job()
        process_read(kept, kept.stdout.readline, "kept Wi-Fi job ready")
        check("off leaves a running job alone", subprocess.run([program, "off"]).returncode == 0 and words() == ["start"])
        kept.stdin.close()
        process_wait(kept, "kept Wi-Fi job exit")
        wait_until(lambda: words() == ["start", "stop", "job"], "kept Wi-Fi job stop log")

        (temporary / "scope").write_text(f"#!/bin/sh\necho $*|tr ' ' - >>{log}\n[ $2 = online ] || exit 0\nsleep 0.5\necho done >>{log}\n")
        (temporary / "scope").chmod(0o755)
        log.write_text("")
        kept = job()
        process_read(kept, kept.stdout.readline, "scoped Wi-Fi job ready")
        kept.stdin.close()
        process_wait(kept, "scoped Wi-Fi job exit")
        check("waiting apps get their turn before Wi-Fi goes", until(lambda: words() == ["start", "hook-wifi", "hook-online", "done", "hook-stop-wifi", "stop", "job"]))

        (temporary / "scope").write_text(f"#!/bin/sh\necho $*|tr ' ' - >>{log}\n")
        log.write_text("")
        kept = job()
        process_read(kept, kept.stdout.readline, "both Wi-Fi hooks job ready")
        check("both hooks ran", until(lambda: words() == ["start", "hook-wifi", "hook-online"]))
        pids = subprocess.run(["pgrep", "-f", str(program)], capture_output=True, text=True).stdout.split()
        # All at the same moment, or the keeper starts to clean up when the job goes.
        for kill in (signal.SIGSTOP, signal.SIGKILL):
            for pid in pids:
                os.kill(int(pid), kill)
        process_wait(kept, "both Wi-Fi hooks job exit")

        def gone(pid):
            try:
                return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] in "ZX"
            except (FileNotFoundError, ProcessLookupError):
                return True

        def nobody():
            """A killed program lets go of its lock a little later, and so does the hook's.
            One that still waits for a lock could even get it on its way out."""
            if not all(map(gone, pids)):
                return False
            for name in ("users", "keeper", "watch"):
                with open(temporary / "run" / name, "rb") as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        return False
            return True

        check("the locks went with their programs", until(nobody))
        check("off cleans up after everything was killed", subprocess.run([program, "off"]).returncode == 0 and words()[3:] == ["hook-stop-wifi", "stop", "job"])
        (temporary / "scope").unlink()

        forms(temporary, program, words, log)
    print(f"bird-phone: ok ({checks} checks)")


def forms(temporary, program, words, log):
    from try_app import App
    form = temporary / "form"
    form.write_text("title\tSIGN IN\nnote\tJust once.\ntext\tuser\tUser name\tbird\nsecret\tpass\tPassword\nchoice\twhat\tSaves|All\n")
    log.write_text("")
    app = App([str(program), "ask", str(form)], stdout=subprocess.PIPE, text=True)
    port = None

    def listening():
        nonlocal port
        for entry in Path(f"/proc/{app.process.pid}/net/tcp").read_text().splitlines()[1:]:
            fields = entry.split()
            links = set()
            for p in Path(f"/proc/{app.process.pid}/fd").iterdir():
                try:
                    links.add(os.readlink(p))
                except FileNotFoundError:
                    pass  # closed since
            if fields[3] == "0A" and f"socket:[{fields[9]}]" in links:
                port = int(fields[1].split(":")[1], 16)
        return port

    check("the page opens", until(listening))
    time.sleep(0.2)
    if os.environ.get("BIRD_SHOT"):
        app.shot(os.environ["BIRD_SHOT"])
    # The code is only on the screen, so the test reads it from the program's memory.
    maps = next(l for l in Path(f"/proc/{app.process.pid}/maps").read_text().splitlines() if str(program) in l)
    base = int(maps.split("-")[0], 16)
    symbol = next(l.split() for l in subprocess.run(["nm", program], capture_output=True, text=True).stdout.splitlines() if l.endswith(" b code"))
    try:
        with open(f"/proc/{app.process.pid}/mem", "rb") as memory:
            memory.seek(base + int(symbol[0], 16))
            code = memory.read(8).decode()
    except OSError:
        print("skip - can't read another process here")
        app.press("b")
        app.end()
        return
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)

    def call(method, path, body=b"", headers=None):
        conn.request(method, path, body or None, headers or {})
        answer = conn.getresponse()
        return answer.status, answer.read()

    check("the page", call("GET", "/")[0] == 200)
    salt = call("GET", "/api/hello")[1].decode()
    first = key = hashlib.sha256(f"bird-phone 1\n{salt}\n{code}".encode()).digest()
    for _ in range(20000):
        key = hashlib.sha256(key + first).digest()
    number = 0

    def post(path, body=b""):
        nonlocal number
        digest = hashlib.sha256(body).hexdigest()
        text = f"0123456789abcdef\n{number}\nPOST\n{path}\n{len(body)}\n{digest}"
        mac = hmac.new(key, text.encode(), hashlib.sha256).hexdigest()[:32]
        number += 1
        return call("POST", path, body, {"X-Bird": f"0123456789abcdef.{number - 1}.{mac}", "X-Body": digest, "Content-Length": str(len(body))})

    check("the form comes", post("/api/open") == (200, form.read_bytes()))
    answer = b"user\tdani\npass\tsecr\xc3\xa9t\nwhat\tAll\n"

    def hide(text, nonce=b"00112233aabbccdd"):
        stream = b"".join(hmac.new(key, b"secret\n%s\n%d" % (nonce, i), hashlib.sha256).digest() for i in range(len(text) // 32 + 1))
        return nonce + b"." + bytes(a ^ b for a, b in zip(text, stream)).hex().encode()

    check("an answer to another form is refused", post("/api/answer", hide(b"other\tx\n"))[0] == 400)
    conn.close()
    check("the answer arrives", post("/api/answer", hide(answer)) == (200, b"ok"))
    check("and comes out", process_read(app.process, app.process.stdout.read, "screen form answers EOF").encode() == answer and app.end() == 0)
    time.sleep(1)
    check("Wi-Fi stays a moment", words() == ["start"])
    check("then goes", until(lambda: words() == ["start", "stop", "job"]))

    app = App([str(program), "ask", str(form)], stdout=subprocess.PIPE, text=True)
    wait_until(lambda: words() and words()[-1] == "start", "screen form Wi-Fi start log")
    time.sleep(0.3)
    app.press("b")
    check("B leaves it", app.end() == 1)
    wait_until(lambda: words() and words()[-1] == "job", "screen form Wi-Fi stop log")
    drawn_elsewhere(program, form, words, log)


def drawn_elsewhere(program, form, words, log):
    """"form": no screen. The code comes out as a line, then the answers."""
    log.write_text("")
    job = subprocess.Popen([program, "form", str(form)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    word, host, code, kind = process_read(job, job.stdout.readline, "headless form page code").split()
    check("the caller gets the code to draw", word == "page" and len(code) == 8 and kind == "open")
    conn = http.client.HTTPConnection("127.0.0.1", int(host.split(":")[1]) if ":" in host else 80, timeout=10)

    def call(method, path, body=b"", headers=None):
        conn.request(method, path, body or None, headers or {})
        answer = conn.getresponse()
        return answer.status, answer.read()

    salt = call("GET", "/api/hello")[1].decode()
    first = key = hashlib.sha256(f"bird-phone 1\n{salt}\n{code}".encode()).digest()
    for _ in range(20000):
        key = hashlib.sha256(key + first).digest()

    def post(number, path, body=b""):
        digest = hashlib.sha256(body).hexdigest()
        text = f"0123456789abcdef\n{number}\nPOST\n{path}\n{len(body)}\n{digest}"
        mac = hmac.new(key, text.encode(), hashlib.sha256).hexdigest()[:32]
        return call("POST", path, body, {"X-Bird": f"0123456789abcdef.{number}.{mac}", "X-Body": digest, "Content-Length": str(len(body))})

    check("the form comes to the phone", post(0, "/api/open") == (200, form.read_bytes()))
    check("the caller hears of the phone", process_read(job, job.stdout.readline, "headless form phone-connected line") == "phone\n")
    answer = b"user\tdani\npass\tx\nwhat\tAll\n"
    nonce = b"00112233aabbccdd"
    stream = hmac.new(key, b"secret\n%s\n0" % nonce, hashlib.sha256).digest() + hmac.new(key, b"secret\n%s\n1" % nonce, hashlib.sha256).digest()
    hidden = nonce + b"." + bytes(a ^ b for a, b in zip(answer, stream)).hex().encode()
    check("the answer arrives there too", post(1, "/api/answer", hidden) == (200, b"ok"))
    conn.close()
    check("and comes out after its line", process_read(job, job.stdout.read, "headless form answers EOF").encode() == b"answers\n" + answer and process_wait(job, "answered headless form exit") == 0)
    check("and Wi-Fi goes", until(lambda: words() == ["start", "stop", "job"]))
    log.write_text("")
    job = subprocess.Popen([program, "form", str(form)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    process_read(job, job.stdout.readline, "second headless form page code")
    job.stdin.close()
    check("closing its input ends it", process_wait(job, "closed-input headless form exit") == 1 and until(lambda: words() == ["start", "stop", "job"]))

    # A form with "again" takes answer after answer on the one code.
    log.write_text("")
    more = form.with_name("form-again")
    more.write_bytes(form.read_bytes() + b"again\t1\n")
    job = subprocess.Popen([program, "form", str(more)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    _, host, code, _ = process_read(job, job.stdout.readline, "repeat form page code").split()
    conn = http.client.HTTPConnection("127.0.0.1", int(host.split(":")[1]) if ":" in host else 80, timeout=10)
    salt = call("GET", "/api/hello")[1].decode()
    first = key = hashlib.sha256(f"bird-phone 1\n{salt}\n{code}".encode()).digest()
    for _ in range(20000):
        key = hashlib.sha256(key + first).digest()
    post(0, "/api/open")
    process_read(job, job.stdout.readline, "repeat form phone-connected line")
    for number in (1, 2):
        stream = hmac.new(key, b"secret\n%s\n0" % nonce, hashlib.sha256).digest() + hmac.new(key, b"secret\n%s\n1" % nonce, hashlib.sha256).digest()
        hidden = nonce + b"." + bytes(a ^ b for a, b in zip(answer, stream)).hex().encode()
        check("answer %d arrives" % number, post(number, "/api/answer", hidden) == (200, b"ok"))
        check("answer %d comes out" % number,
              process_read(job, lambda: "".join(job.stdout.readline() for _ in range(4)),
                           f"repeat form answer {number} lines").encode() == b"answers\n" + answer)
    conn.close()
    job.stdin.close()
    check("and ends well when closed", process_wait(job, "repeat form exit") == 0 and until(lambda: words() == ["start", "stop", "job"]))


if __name__ == "__main__":
    main()
