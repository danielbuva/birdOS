#!/usr/bin/env python3
"""The transfer server (apps/file-transfer, docs/TRANSFER.md) against a real
folder: who gets in, what may be written where, and what a cut leaves."""
import fcntl
import hashlib
import hmac
import http.client
import os
from pathlib import Path
import shutil
import subprocess
from host_wait import process_read
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "apps/kit"))
from try_app import App  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC", "clang")
FLAGS = ["-std=gnu17", "-O0", "-g", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/tools/phone", f"-I{ROOT}/apps/kit"]
KIT = [f"{ROOT}/apps/kit/bird-kit.c", f"{ROOT}/apps/kit/qrcodegen.c"]
passed = 0


def check(what, true):
    global passed
    if not true:
        sys.exit(f"FAIL - {what}")
    passed += 1


def compile_(source, out, *extra):
    sanitize = ["-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"]
    for flags in (sanitize, []):
        done = subprocess.run([CC, *FLAGS, *flags, *extra, str(source), "-o", str(out)], capture_output=True, text=True)
        if done.returncode == 0:
            return
        if "sanitizer" not in done.stderr and "clang_rt" not in done.stderr:
            sys.exit(done.stderr)
        print("skip - no sanitizer runtime on this host")
    sys.exit(done.stderr)


def stretch(code, salt):
    first = hashlib.sha256(f"bird-phone 1\n{salt}\n{code}".encode()).digest()
    key = first
    for _ in range(20000):
        key = hashlib.sha256(key + first).digest()
    return key


class Page:
    """What the page in the browser does, as small as possible."""

    def __init__(self, server, code=None, name="0123456789abcdef"):
        self.server, self.name, self.number = server, name, 0
        self.conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=20)
        salt = self.raw("GET", "/api/hello")[1].decode()
        self.key = stretch(code or server.code, salt)

    def raw(self, method, path, body=b"", headers=None):
        try:
            self.conn.request(method, path, body or None, headers or {})
            answer = self.conn.getresponse()
            return answer.status, answer.read()
        except (http.client.HTTPException, ConnectionError):
            self.conn.close()
            raise

    def proof(self, method, path, length, body_hash, number=None):
        number = self.number if number is None else number
        text = f"{self.name}\n{number}\n{method}\n{path}\n{length}\n{body_hash}"
        mac = hmac.new(self.key, text.encode(), hashlib.sha256).hexdigest()[:32]
        return f"{self.name}.{number}.{mac}"

    def post(self, path, body=b""):
        body = body.encode() if isinstance(body, str) else body
        digest = hashlib.sha256(body).hexdigest() if path != "/api/put" else ""
        headers = {"X-Bird": self.proof("POST", path, len(body), digest), "Content-Length": str(len(body))}
        if digest:
            headers["X-Body"] = digest
        self.number += 1
        return self.raw("POST", path, body, headers)

    def put(self, *records):
        """(path, bytes[, seen[, whole size, offset]])"""
        body = b""
        for path, data, *rest in records:
            seen = rest[0] if rest else "-"
            size, offset = rest[1:3] if len(rest) > 1 else (len(data), 0)
            body += f"{path}\t{size}\t{offset}\t{len(data)}\t{seen}\t1700000000\n".encode() + data
        status, text = self.post("/api/put", body)
        check("a put is answered", status == 200)
        return [line.split("\t") for line in text.decode().splitlines()]

    def get_file(self, path):
        from urllib.parse import quote
        target = "/api/file?" + quote(path)
        proof = self.proof("GET", target, 0, "")
        self.number += 1
        return self.raw("GET", f"{target}&x={proof}")


class Server:
    def __init__(self, program, root):
        self.process = subprocess.Popen([program, "serve", root, "127.0.0.1", "0"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True)
        line = process_read(self.process, self.process.stdout.readline, "file-transfer server code").split()
        check("the server says its code", line and line[0] == "code")
        self.code, self.port = line[1], int(line[2].split(":")[1])

    def end(self):
        self.process.stdin.close()
        status = self.process.wait(20)
        self.process.stdout.close()
        return status


def seen(path):
    info = path.stat()
    return f"{info.st_size}.{int(info.st_mtime)}"


def main():
    if sys.platform != "linux":
        print("SKIP: the transfer server needs Linux's headers")
        sys.exit(77)
    if not shutil.which(CC):
        print(f"SKIP: no {CC} on this host")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-transfer.") as temporary:
        temporary = Path(temporary)
        card = temporary / "card"
        (card / "Bird/state").mkdir(parents=True)
        (card / "Bird/state/save-profile").write_text("bird-saves-v1\n")
        (card / "Bird/library").mkdir()
        (card / "Bird/library/inventory.tsv").write_text("section\n")
        (card / "ROMS/GBA").mkdir(parents=True)
        (card / "ROMS/GBA/Old.gba").write_bytes(b"old game")
        unsaved = temporary / "unsaved-1"
        shutil.copy(ROOT / "kernel/rocknix/stock-root/run-content.sh", temporary / "cores.sh")
        generated = temporary / "generated"
        generated.mkdir()
        (generated / "page.generated.h").write_text("static const unsigned char page[] = {31, 139};\n")
        source = generated / "transfer.c"
        shutil.copy(ROOT / "apps/file-transfer/transfer.c", source)
        program = temporary / "transfer"
        compile_(source, program, *KIT, f'-DTRANSFER_CORES="{temporary}/cores.sh"', f'-DFILES_UNSAVED="{temporary}/unsaved-*"', f'-DFILES_SAVES="{temporary}/saves.lock"')

        without_phone(temporary, source)
        door(program, card)
        files(program, card, unsaved)
        replays(program, card)
        cuts(temporary, card)
    print(f"file transfer: ok ({passed} checks)")


def without_phone(temporary, source):
    """A build without bird-phone says so. It once said "Connecting to Wi-Fi..." for ever."""
    program = temporary / "alone"
    compile_(source, program, *KIT, f'-DBIRD_PHONE="{temporary}/no-such-program"')
    app = App([str(program)])
    app.settle(0.5)
    app.press("a")
    check("without bird-phone, A closes the message and the app", app.end() == 0)


def door(program, card):
    server = Server(program, card)
    page = Page(server)
    check("the page needs no code", page.raw("GET", "/")[0] == 200)
    check("nothing else opens without it", page.raw("POST", "/api/list", b"ROMS")[0] == 403)
    page = Page(server)
    status, text = page.post("/api/open")
    check("the code opens it", status == 200 and b"\nsaves\t1\n" in text)
    check("the cores come from the installed release", b"core\tGBA\tmgba\n" in text and b"core\tNDS" not in text)
    # The same request again, as someone who recorded it would send it.
    body = b"ROMS"
    headers = {"X-Bird": page.proof("POST", "/api/list", 4, hashlib.sha256(body).hexdigest()),
               "X-Body": hashlib.sha256(body).hexdigest(), "Content-Length": "4"}
    page.number += 1
    check("a request works once", page.raw("POST", "/api/list", body, headers)[0] == 200)
    check("and not twice", page.raw("POST", "/api/list", body, headers)[0] == 403)
    page = Page(server, name="aaaaaaaaaaaaaaaa")
    page.post("/api/open")
    good = page.proof("POST", "/api/remove", 4, hashlib.sha256(b"ROMS").hexdigest())
    check("a changed body is refused", page.raw("POST", "/api/remove", b"SAVE", {
        "X-Bird": good, "X-Body": hashlib.sha256(b"ROMS").hexdigest()})[0] == 400)
    for headers in ({"Host": "evil.example"}, {"Origin": "http://evil.example"}, {"Origin": "null"}):
        check(f"refused: {headers}", Page(server).raw("GET", "/", headers=headers)[0] == 421)
    check("a broken head is refused", Page(server).raw("GET", "/", headers={"Content-Length": "x"})[0] == 400)
    check("chunks are refused", Page(server).raw("GET", "/", headers={"Transfer-Encoding": "chunked"})[0] == 411)
    check("ends with its input", server.end() == 0)

    server = Server(program, card)
    second = subprocess.run([program, "serve", card, "127.0.0.1", "0"], capture_output=True)
    check("only one at a time", second.returncode == 16)
    for i in range(5):
        check("a wrong code is refused", Page(server, "WRONGXYZ", f"{i:016x}").post("/api/open")[0] == 403)
    check("five wrong codes close the door", server.process.wait(10) == 5)
    server.process.stdin.close()
    server.process.stdout.close()


def files(program, card, unsaved):
    server = Server(program, card)
    page = Page(server)
    page.post("/api/open")
    many = [(f"ROMS/Ports/tiny/data/{i}.txt", str(i).encode()) for i in range(500)]
    check("many small files in one go", page.put(*many) == [["ok", ""]] * 500)
    check("all there", (card / "ROMS/Ports/tiny/data/499.txt").read_bytes() == b"499")
    check("with their own time", int((card / "ROMS/Ports/tiny/data/499.txt").stat().st_mtime) == 1700000000)
    check("an empty file too", page.put(("ROMS/Ports/tiny/empty", b"")) == [["ok", ""]])

    bad = ["ROMS/../Bird/x", "/ROMS/GBA/x", "Bird/state/save-profile", "States/x/y", "ROMS", "ROMS/", "etc/passwd",
           "ROMS/GBA/a\x01b", "ROMS/GBA/a:b", "ROMS/GBA/.bird-x", "ROMS//x", "ROMS/GBA/trailing.", "ROMS/savestates/x",
           "ROMS/GBA/" + "x" * 251]
    check("bad names are refused", page.put(*[(path, b"x") for path in bad]) == [["name", ""]] * len(bad))
    os.symlink("/tmp", card / "ROMS/link")
    check("never through a link", page.put(("ROMS/link/escaped", b"x"))[0][0] == "failed")
    check("nothing escaped", not Path("/tmp/escaped").exists())
    (card / "ROMS/link").unlink()

    old = card / "ROMS/GBA/Old.gba"
    check("an old file is not replaced unseen", page.put(("ROMS/GBA/Old.gba", b"new")) == [["changed", ""]])
    check("nor when it changed since", page.put(("ROMS/GBA/Old.gba", b"new", "8.1")) == [["changed", ""]])
    check("it is still there", old.read_bytes() == b"old game")
    check("with a yes it is replaced", page.put(("ROMS/GBA/Old.gba", b"new", seen(old))) == [["ok", ""]])
    check("and no copy stays", old.read_bytes() == b"new" and not list(old.parent.glob("*.bird-*")))

    save = card / "Saves/mgba_p2/GBA/Old.gba/Old.srm"
    name = str(save.relative_to(card))
    check("a new save", page.put((name, b"first")) == [["ok", ""]])
    answer = page.put((name, b"second", seen(save)))
    check("the old save stays beside it", answer == [["ok", name + ".bird-1"]])
    check("both are whole", save.read_bytes() == b"second" and Path(f"{save}.bird-1").read_bytes() == b"first")
    # Other emulators and ports keep theirs under ROMS.
    for name_ in ("ROMS/NDS/Mario.dsv", "ROMS/bios/dc/vmu_save_A1.bin", "ROMS/Ports/celeste/Saves/0.celeste"):
        one = card / name_
        check("a save under ROMS", page.put((name_, b"first")) == [["ok", ""]])
        check("its old one stays too", page.put((name_, b"second", seen(one))) == [["ok", name_ + ".bird-1"]])
        check("both are there", one.read_bytes() == b"second" and Path(f"{one}.bird-1").read_bytes() == b"first")
    port = card / "ROMS/Ports/celeste/game.data"
    page.put((str(port.relative_to(card)), b"first"))
    check("the rest of a port", page.put((str(port.relative_to(card)), b"second", seen(port))) == [["ok", ""]])
    psp = card / "ROMS/PSP/PSP/SAVEDATA/ULUS10064DATA00/DATA.BIN"
    check("a PSP save", page.put((str(psp.relative_to(card)), b"first")) == [["ok", ""]])
    check("no file of it is replaced alone",
          page.put((str(psp.relative_to(card)), b"second", seen(psp))) == [["psp", ""]] and psp.read_bytes() == b"first")
    unsaved.mkdir()
    check("not while a game still saves", page.put((name, b"third", seen(save))) == [["busy", ""]])
    kart = card / "ROMS/NDS/Mario.dsv"
    check("nor is one deleted", "busy" in str(page.post("/api/remove", "ROMS/NDS/Mario.dsv")) and kart.exists())
    unsaved.rmdir()
    check("one name twice asks", page.put(("ROMS/GBA/A.gba", b"1"), ("ROMS/GBA/a.gba", b"2")) == [["ok", ""], ["changed", ""]])

    big = os.urandom(5 << 20)
    path = "ROMS/PS/Big.chd"
    half = len(big) // 2
    check("a piece of a big file", page.put((path, big[:half], "-", len(big), 0)) == [["ok", ""]])
    check("no half file under its name", not (card / path).exists())
    check("it knows how far it got", page.post("/api/held", path)[1] == f"{half}\n".encode())
    # The connection breaks in the middle of the next piece.
    part = big[half:]
    head = f"{path}\t{len(big)}\t{half}\t{len(part)}\t-\t0\n".encode()
    proof = page.proof("POST", "/api/put", len(head) + len(part), "")
    page.number += 1
    broken = http.client.HTTPConnection("127.0.0.1", server.port)
    broken.putrequest("POST", "/api/put")
    broken.putheader("X-Bird", proof)
    broken.putheader("Content-Length", str(len(head) + len(part)))
    broken.endheaders()
    broken.send(head + part[:1000000])
    time.sleep(0.3)
    broken.close()
    time.sleep(0.3)
    held = int(page.post("/api/held", path)[1])
    check("a break keeps what arrived", held == half + 1000000)
    check("and goes on from there", page.put((path, big[held:], "-", len(big), held)) == [["ok", ""]])
    check("the big file is whole", (card / path).read_bytes() == big)

    status, text = page.post("/api/stat", f"{path}\nROMS/GBA\nROMS/GBA/none.gba\nBird/state/save-profile")
    there = text.decode().split("\n")
    check("what is there", there[0].startswith(f"{len(big)}.") and there[1:4] == ["d", "-", "name"])
    check("top folders", b"\tROMS\n" in page.post("/api/list")[1] and b"Bird" not in page.post("/api/list")[1])
    check("a folder", b"\tOld.gba\n" in page.post("/api/list", "ROMS/GBA")[1])
    check("all below", b"\tGBA/Old.gba/Old.srm\n" in page.post("/api/tree", "Saves/mgba_p2")[1])
    status, data = page.get_file(path)
    check("a download is whole", status == 200 and data == big)
    check("the system's files stay private", page.get_file("Bird/state/save-profile")[0] == 404)
    check("rename", page.post("/api/rename", "ROMS/GBA/A.gba\nROMS/GBA/B.gba")[1] == b"ok\n")
    for where, there, frm, to, word in (
            ("Saves/mgba_p2/GBA/B.gba/B.srm", True, "GBA/B.gba", "GBA/C.gba", b"saves"),
            ("Saves/mgba_p2/GBA/C.gba/C.srm", True, "GBA/B.gba", "GBA/C.gba", b"others"),
            ("Saves/mgba_p2/GBA/B.gba/B.srm", False, "GBA/B.gba", "GBA/C.gba", b"ok"),        # made at a start, never saved
            ("Bird/players/2/States/mgba_p2/GBA/B.gba/B.state", True, "GBA", "GBA2", b"saves"),
            ("ROMS/NDS/Pair.dsv", True, "NDS/Pair.nds", "NDS/Pear.nds", b"saves"),
            ("Bird/players/2/nds/Pair.dsv", True, "NDS/Pair.nds", "NDS/Pear.nds", b"saves"),
            ("ROMS/NDS/Pair@0123abcd.dsv", True, "NDS/Pair.nds", "NDS/Pear.nds", b"saves"),         # only a place of its own
            ("Bird/players/2/nds/Pair@0123abcd.dsv", True, "NDS/Pair.nds", "NDS/Pear.nds", b"saves"),
            ("Saves/mgba_p2/GBA/B.gba@0123abcd/B.srm", True, "GBA/B.gba", "GBA/C.gba", b"saves"),
            ("Saves/mgba_p2/GBA/B.gba@was/B.srm", True, "GBA/B.gba", "GBA/C.gba", b"ok"),
            ("ROMS/NDS/Pair 2.dsv", True, "NDS/Pair.nds", "NDS/Pear.nds", b"ok"),
            ("ROMS/NDS/Pair.dsv", True, "NDS/Pair.nds", "NDS/Shelf/Pair.nds", b"ok")):         # by its name alone
        (card / where).parent.mkdir(parents=True, exist_ok=True)
        if there:
            (card / where).write_bytes(b"save")
        (card / "ROMS/NDS").mkdir(exist_ok=True)
        (card / "ROMS/NDS/Pair.nds").write_bytes(b"game")
        got = page.post("/api/rename", f"ROMS/{frm}\nROMS/{to}")[1]
        check(f"renaming {frm} with {where}", got == word + b"\n")
        if word != b"ok":
            check("nothing was renamed", (card / "ROMS" / frm).exists())
            check("unless asked to", page.post("/api/rename", f"ROMS/{frm}\nROMS/{to}\nanyway")[1] == b"ok\n")
        os.rename(card / "ROMS" / to, card / "ROMS" / frm)
        if there:
            (card / where).unlink()
    check("rename never replaces", page.post("/api/rename", "ROMS/GBA/B.gba\nROMS/GBA/Old.gba")[1] == b"exists\n")
    check("remove a folder", page.post("/api/remove", "ROMS/Ports/tiny")[1] == b"ok\n" and not (card / "ROMS/Ports/tiny").exists())
    check("saves are not removed", page.post("/api/remove", name)[1] == b"name\n" and save.exists())
    check("nor a top folder", page.post("/api/remove", "ROMS")[1] == b"name\n")
    pieces_cross(server, page, card)
    page.put(("ROMS/PS/Left.chd", b"x" * 100, "-", 200, 0))
    server.end()
    check("nothing is left over", not list((card / "Bird/incoming").iterdir()))


def pieces_cross(server, page, card):
    """A piece still arriving loses its place to nine others. Its last bytes
    must not land in a file that came after it."""
    path, size = "ROMS/PS/Slow.chd", 4000
    head = f"{path}\t{size}\t0\t2000\t-\t0\n".encode()
    proof = page.proof("POST", "/api/put", len(head) + 2000, "")
    page.number += 1
    slow = http.client.HTTPConnection("127.0.0.1", server.port, timeout=20)
    slow.putrequest("POST", "/api/put")
    slow.putheader("X-Bird", proof)
    slow.putheader("Content-Length", str(len(head) + 2000))
    slow.endheaders()
    slow.send(head + b"S" * 1000)
    time.sleep(0.3)
    names = [f"ROMS/PS/Other{i}.chd" for i in range(9)]
    for name in names:
        check("another big file starts", page.put((name, b"o" * 10, "-", 2000, 0)) == [["ok", ""]])
    slow.send(b"S" * 1000)
    answer = slow.getresponse()
    check("the piece that lost its place says so", answer.read().split(b"\t")[0] == b"changed")
    slow.close()
    for name in names[1:]:
        page.put((name, b"o" * 1990, "-", 2000, 10))
    check("no byte of it is in another file",
          all(b"S" not in (card / name).read_bytes() for name in names[1:] if (card / name).exists()))


def replays(program, card):
    """What was recorded stays used, however many pages were opened since."""
    server = Server(program, card)
    first = Page(server, name="f" * 16)
    first.post("/api/open")
    introduction = {"X-Bird": first.proof("POST", "/api/open", 0, hashlib.sha256(b"").hexdigest(), 0),
                    "X-Body": hashlib.sha256(b"").hexdigest(), "Content-Length": "0"}
    rename = b"ROMS/GBA/Old.gba\nROMS/GBA/Older.gba\nanyway"
    digest = hashlib.sha256(rename).hexdigest()
    recorded = {"X-Bird": first.proof("POST", "/api/rename", len(rename), digest), "X-Body": digest,
                "Content-Length": str(len(rename))}
    check("the first time counts", first.post("/api/rename", rename)[1] == b"ok\n")
    for i in range(12):
        Page(server, name=f"{i:016x}").post("/api/open")
    os.rename(card / "ROMS/GBA/Older.gba", card / "ROMS/GBA/Old.gba")
    first.raw("POST", "/api/open", b"", introduction)
    check("a recording is refused", first.raw("POST", "/api/rename", rename, recorded)[0] == 403)
    check("and changed nothing", (card / "ROMS/GBA/Old.gba").exists())
    server.end()


STEPS = ["written", "synced", "moved aside", "aside synced", "named", "names synced", "cleaned"]
CUT = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static const char *cut_at, *last = "";
#define FILES_STEP(name) do { last = name; if (cut_at && !strcmp(cut_at, name)) _exit(9); } while (0)
/* The card says no: to the flush of the copies, or to the new names, one of them after it lost the old file. */
static int refused(const char *how, const char *step)
{
    if (!cut_at || strcmp(cut_at, how) || strcmp(last, step))
        return 0;
    errno = EIO;
    return 1;
}
static int sim_syncfs(int fd) { return refused("no flush", "moved aside") ? -1 : syncfs(fd); }
static int sim_renameat(int a, const char *from, int b, const char *to)
{
    if (refused("no name", "aside synced"))
        return -1;
    if (refused("half a name", "aside synced")) {
        if (!strcmp(to, "Old.srm"))
            unlinkat(b, to, 0);
        errno = EIO;
        return -1;
    }
    return renameat(a, from, b, to);
}
#define syncfs sim_syncfs
#define renameat sim_renameat
#include "bird-files.h"
int main(int argc, char **argv)
{
    struct files files;
    struct files_item items[3] = {{.path = "ROMS/GBA/New.gba"}, {.path = "ROMS/GBA/Old.gba"}, {.path = "Saves/c/Old/Old.srm"}};
    if (!files_open(&files, argv[1]))
        return 1;
    if (argc < 3)
        return 0;
    cut_at = argv[2];
    for (int i = 0; i < 3; i++) {
        struct stat info;
        int fd = files_stage(&files, &items[i].stage);
        if (write(fd, "new", 3) != 3 || close(fd))
            return 1;
        if (!files_stat(files.root, items[i].path, &info))
            items[i].seen = (struct files_seen){true, info.st_size, info.st_mtime};
    }
    files_commit(&files, items, 3);
    for (int i = 0; i < 3; i++)
        free(items[i].kept);
    free(files.left);
    return items[0].result || items[1].result || items[2].result;
}
"""


def cuts(temporary, card):
    """The program dies at each step. The next one has to find every old file."""
    (temporary / "cut.c").write_text(CUT)
    compile_(temporary / "cut.c", temporary / "cut", "-Wno-unused-function", f'-DFILES_UNSAVED="{temporary}/unsaved-*"', f'-DFILES_SAVES="{temporary}/saves.lock"')
    for step in [*STEPS, "never"]:
        shutil.rmtree(card)
        old, save = card / "ROMS/GBA/Old.gba", card / "Saves/c/Old/Old.srm"
        for path in (old, save):
            path.parent.mkdir(parents=True)
            path.write_bytes(b"old")
        status = subprocess.run([temporary / "cut", card, step]).returncode
        check(f"cut at {step}", status == (0 if step == "never" else 9))
        check(f"{step}: a game that starts now has its save", save.exists() and save.read_bytes() in (b"old", b"new"))
        check("repaired", subprocess.run([temporary / "cut", card]).returncode == 0)
        done = STEPS.index(step) >= STEPS.index("named") if step != "never" else True
        want = b"new" if done else b"old"
        check(f"{step}: the game is whole", old.read_bytes() == want)
        check(f"{step}: the save is whole", save.read_bytes() == want)
        kept = Path(f"{save}.bird-1")
        check(f"{step}: the old save is kept once", kept.exists() == done and (not done or kept.read_bytes() == b"old"))
        check(f"{step}: no other leftovers", not list(old.parent.glob("*.bird-*")) and not list((card / "Bird/incoming").iterdir()))
        check(f"{step}: the new game", (card / "ROMS/GBA/New.gba").exists() == done)
    # The card refuses in the middle. A copy goes only when the save it was made from is in place.
    for how, there, copies in (("no flush", True, 1), ("no name", True, 0), ("half a name", False, 1)):
        shutil.rmtree(card)
        save.parent.mkdir(parents=True)
        save.write_bytes(b"old")
        check(f"{how}: it says so", subprocess.run([temporary / "cut", card, how]).returncode == 1)
        kept = list(save.parent.glob("*.bird-*"))
        check(f"{how}: the old save", save.exists() == there and (not there or save.read_bytes() == b"old"))
        check(f"{how}: its copy", len(kept) == copies and all(k.read_bytes() == b"old" for k in kept))
        # What the card took is there again as soon as one of the apps opens.
        if not there:
            subprocess.run([temporary / "cut", card])
            check(f"{how}: the save is back", save.exists() and save.read_bytes() == b"old")
    # A sync puts a save in place under this lock. Ours was made against the one before.
    shutil.rmtree(card)
    save.parent.mkdir(parents=True)
    save.write_bytes(b"old")
    with open(temporary / "saves.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        program = subprocess.Popen([temporary / "cut", card, "never"])
        time.sleep(1)
        waits = program.poll() is None
        save.write_bytes(b"from the server")
    program.wait(10)
    check("it waits for a sync, and leaves its save", waits and save.read_bytes() == b"from the server")
    # Putting one back after a cut waits too, and then sees the sync's.
    kept = Path(f"{save}.bird-1")
    kept.write_bytes(b"old")
    save.unlink()
    (card / "Bird/incoming/journal").write_text("Saves/c/Old/Old.srm\tSaves/c/Old/Old.srm.bird-1\n")
    with open(temporary / "saves.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        program = subprocess.Popen([temporary / "cut", card])
        time.sleep(1)
        waits = program.poll() is None
        save.write_bytes(b"from the server")
    program.wait(10)
    check("a repair waits for a sync", waits and save.read_bytes() == b"from the server" and kept.read_bytes() == b"old")
    # Another player's Saves are a mount of their own, which nothing can be renamed into.
    own = card.parent / "own"
    for new in (False, True):
        shutil.rmtree(card)
        shutil.rmtree(own, ignore_errors=True)
        (card / "Saves").mkdir(parents=True)
        (own / "c/Old").mkdir(parents=True)
        if not new:
            (own / "c/Old/Old.srm").write_bytes(b"old")
        result = subprocess.run(["unshare", "-rm", "sh", "-c", 'mount --bind "$1" "$2/Saves" || exit 77; exec "$3" "$2" never',
                                 "sh", own, card, temporary / "cut"])
        if result.returncode == 77 or not (card / "ROMS").exists():
            print("skip - another player's saves (no mounts here)")
            break
        found = {p.name: p.read_bytes() for p in (own / "c/Old").iterdir()}
        check("a save for another player", found == ({"Old.srm": b"new"} if new else {"Old.srm": b"new", "Old.srm.bird-1": b"old"}))
        check("nothing for the first one", not list((card / "Saves").iterdir()))
    # The last game's save is still on its way to the card.
    shutil.rmtree(card)
    save.parent.mkdir(parents=True)
    save.write_bytes(b"old")
    (temporary / "unsaved-1").write_text("")
    subprocess.run([temporary / "cut", card, "never"])
    (temporary / "unsaved-1").unlink()
    check("a save waits for the last game's", save.read_bytes() == b"old" and not Path(f"{save}.bird-1").exists())
    check("a game doesn't", (card / "ROMS/GBA/New.gba").read_bytes() == b"new")


if __name__ == "__main__":
    main()
