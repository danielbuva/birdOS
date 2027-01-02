#!/usr/bin/env python3
"""Write table.blood, the facts the start model takes from birdOS's source.

usage: gen.py          rewrite table.blood
       gen.py --check  fail if the source moved on: the table differs, or a
                       piece of code the model copies by hand has changed

A side check like the rest of this folder: nothing in birdOS builds with it.
"""
import ast
import hashlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "table.blood"
INIT = "tools/system/bird-init.c"

# What each user needs, beyond test-bird-init.py's USES (which is read from there):
# the things a chosen game or app needs, and where the code says so.
GAME_NEEDS = {
    # RetroArch, straight on the panel (bird-run.h, session and contracts).
    "RETRO": ["rocknix-automount",  # the games
              "bird-mounts",        # /tmp/cores and the other views (overlays[] in bird-init.h)
              "bird-dev",           # the pad's udev record (bird-dev.c)
              "pipewire"],          # audio_ready() in bird-run.h waits for it
    # An application with a window, under bird-kiosk.
    "KIOSK": ["rocknix-automount", "bird-mounts", "bird-dev", "pipewire", "seatd"],
}
# The code that the four models copy by hand. A change means: read the
# change, put it into the model, then update the mark with `gen.py --marks`.
COPIED = {
    # The replay chooses which files are present. A different condition can
    # change which services take part without changing a dependency.
    "tools/system/bird-init.h:.if_exists": "l", "tools/system/bird-init.h:.unless_exists": "l",
    f"{INIT}:settled": "f", f"{INIT}:pull": "f", f"{INIT}:not_failed": "f", f"{INIT}:start": "f",
    f"{INIT}:schedule": "f", f"{INIT}:stop": "f", f"{INIT}:exited": "f", f"{INIT}:timer": "f",
    f"{INIT}:begin_shutdown": "f", f"{INIT}:finish_shutdown": "f", f"{INIT}:control": "f",
    "tools/system/bird-run.h:contracts": "f", "tools/system/bird-run.h:wait_contract": "f",
    "tools/system/bird-run.h:wait_views": "f", "tools/system/bird-run.h:session": "f",
    f"{INIT}:watch_card": "f", f"{INIT}:leave_without_card": "f", f"{INIT}:all_ended": "f",
    "kernel/rocknix/stock-root/supervisor.sh:not_leaving": "s",
    f"{INIT}:card_stuck": "f", f"{INIT}:arm_timer": "f",
    f"{INIT}:awaiting_end": "f", f"{INIT}:reap": "f",
    "kernel/rocknix/stock-root/run-content.sh:wait_application_contract": "s",
    "kernel/rocknix/stock-root/run-content.sh:ensure_content_services": "s",
    "tools/system/bird-run.h:needs_audio": "f", "tools/system/bird-run.h:audio_ready": "f",
    "kernel/rocknix/stock-root/supervisor.sh:load_early_launcher": "s",
    "kernel/rocknix/stock-root/supervisor.sh:accept_early_frame": "s",
    "kernel/rocknix/stock-root/supervisor.sh:adopt_early_launcher": "s",
    "kernel/rocknix/stock-root/supervisor.sh:supervisor_signal": "s",
    "kernel/rocknix/stock-root/supervisor.sh:leave_logs": "s",
    "kernel/rocknix/stock-root/supervisor.sh:stop_first_game": "s",
    "kernel/rocknix/stock-root/supervisor.sh:first_game": "s",
    "kernel/rocknix/stock-root/supervisor.sh:join_first_game": "s",
    "kernel/rocknix/stock-root/supervisor.sh:run_games": "s",
    "kernel/rocknix/stock-root/supervisor.sh:run_content": "s",
    "kernel/rocknix/stock-root/supervisor.sh:wait_content_cleanup": "s",
    "kernel/rocknix/stock-root/supervisor.sh:early_menu_stopped": "s",
    "kernel/rocknix/stock-root/supervisor.sh:leave_own_theme": "s",
    "kernel/rocknix/stock-root/supervisor.sh:menu_crashed": "s",
    "kernel/rocknix/stock-root/supervisor.sh:home_write_wait": "s",
    "kernel/rocknix/stock-root/supervisor.sh:switch_menu": "s",
    "kernel/rocknix/stock-root/supervisor.sh:theme_write_start": "s",
    "kernel/rocknix/stock-root/supervisor.sh:theme_refused": "s",
    "kernel/rocknix/stock-root/supervisor.sh:read_completed_handoff_action": "s",
    "kernel/rocknix/stock-root/supervisor.sh:dispatch_handoff_action": "s",
    "tools/system/bird-first.h": "a",
    "launcher/bird-launcher.c:probe_storage": "f", "launcher/bird-launcher.c:select_current": "f",
    "launcher/bird-launcher.c:write_handoff_action": "f",
    "kernel/rocknix/stock-root/bird-early.sh:root-ready": "c",
    "kernel/rocknix/stock-root/bird-early.sh:watchdog": "c",
    "tools/system/bird-dev.c:second_card": "f", "tools/system/bird-dev.c:watch": "f",
    "tools/system/bird-owner.h:second_ready": "f", "bird-second-card.py": "a",
    "kernel/rocknix/provision/two_lines.py": "a",
    "kernel/rocknix/stock-root/post-flash.sh": "a",
    "tools/system/early-ahead.c:ahead": "f",
    "kernel/rocknix/stock-root/bird-wait-tf1.c:wait_file": "f",
    "kernel/rocknix/stock-root/bird-wait-tf1.c:wait_change": "f",
    "kernel/rocknix/stock-root/bird-wait-tf1.c:open_partitions": "f",
    "kernel/rocknix/build-stock-root-early-initramfs.sh:bird_ahead_end": "l",
}


def text(rel):
    return (ROOT / rel).read_text()


def piece(key, kind):
    """The source text a mark covers: a whole file, a C or shell function, a case arm or every line with a word."""
    rel, _, name = key.partition(":")
    body = text(rel)
    if kind == "a":
        return body
    if kind == "l":
        found = [line for line in body.splitlines(True) if name in line]
        found = found and ["".join(found)]
    elif kind == "s":
        found = re.search(rf"^{name}\(\) \{{.*?^\}}\n", body, re.M | re.S)
    elif kind == "c":
        found = re.search(rf"^\t{name}\)\n.*?^\t\t;;\n", body, re.M | re.S)
    else:
        found = re.search(rf"^(?:static )?[^\n;=]*\b{name}\([^;{{]*\)\s*\{{.*?^\}}\n", body, re.M | re.S)
    if not found:
        raise SystemExit(f"{key}: not found, the model's source moved")
    return found[0]


def marks():
    return {k: hashlib.sha256(piece(k, v).encode()).hexdigest()[:16] for k, v in COPIED.items()}


PARTS = True  # A build with emulators in parts. replay.py clears it for the log of a build without.


def table():
    """bird-init.h's services, in table order."""
    src = re.sub(r'("(?:\\.|[^"\\])*")|/\*.*?\*/', lambda m: m[1] or "",
                 text("tools/system/bird-init.h"), flags=re.S)
    src = re.sub(r"^#ifdef BIRD_PARTS\n(.*?)(?:^#else\n(.*?))?^#endif\n",
                 lambda m: (m[1] if PARTS else m[2]) or "", src, flags=re.M | re.S)
    words = dict(re.findall(r'^#define (\w+) ("[^"]*")$', src, re.M))
    src = src[src.index("static const struct service services[] = {"):]
    src = re.sub(r"(\.\w+ = )(\w+)\b", lambda m: m[1] + words.get(m[2], m[2]), src)
    src = re.sub(r"#ifdef BIRD_INIT_CHECK.*?#endif", "", src, flags=re.S)
    out = []
    starts = [m.start() for m in re.finditer(r'\{ \.name = "', src)]
    for a, b in zip(starts, starts[1:] + [len(src)]):
        e = src[a:b]
        def field(name, pattern=r'"([^"]*)"'):
            f = re.search(rf"\.{name} = {pattern}", e)
            if not f and f".{name} = " in e:
                raise SystemExit(f"{e.split(',')[0]}: .{name} is written in a way this does not read")
            return f[1] if f else None
        out.append(dict(
            name=field("name"), simple=field("kind", r"(\w+)") == "SIMPLE",
            after=(field("after") or "").split(), requires=(field("requires") or "").split(),
            on_demand=".on_demand = true" in e, ignore=".ignore_failure = true" in e,
            probed=".ready_path" in e or ".ready_bus" in e,
            limit=".wait_ms" in e,
            restart=field("restart", r"(\w+)") or "NEVER"))
    return out


def test_uses():
    """USES and AFTER_A_GAME_CAN_START from test-bird-init.py, so there is one list."""
    tree = ast.parse(text("kernel/rocknix/tests/test-bird-init.py"))
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name == "USES":
                found[name] = {k: v.split() for k, v in ast.literal_eval(node.value).items()}
            if name == "AFTER_A_GAME_CAN_START":
                found[name] = ast.literal_eval(node.value.func.value).split()
    return found["USES"], found["AFTER_A_GAME_CAN_START"]


def constant(rel, pattern):
    found = re.search(pattern, text(rel), re.M)
    if not found:
        raise SystemExit(f"{rel}: {pattern} not found")
    return int(found[1])


def ident(name):
    return name.upper().replace("-", "_")


def emit():
    services = table()
    names = [s["name"] for s in services]
    assert len(names) <= 64, "the model keeps one bit per service in a u64"
    uses, late = test_uses()
    index = {n: i for i, n in enumerate(names)}
    mask = lambda ns: " | ".join(f"bit({index[n]}u8)" for n in ns) or "0u64"
    flag = lambda key: mask([s["name"] for s in services if key(s)])
    out = ["// Written by gen.py from tools/system/bird-init.h and test-bird-init.py. Do not edit.",
           "// SPDX-License-Identifier: GPL-2.0-or-later", "namespace sm", "",
           f"pub const N: u8 = {len(names)}u8;"]
    out += [f"pub const {ident(n)}: u8 = {i}u8;" for n, i in index.items()]
    out += ["", "pub fn bit(i: u8) -> u64 { 1u64 << i.to_u64() }", "", "pub fn name(i: u8) -> str {"]
    out += ["    " + " else ".join(f'if i == {i}u8 {{ "{n}" }}' for n, i in index.items()) + ' else { "?" }', "}"]
    for fn, values in (("after_of", [mask(s["after"]) for s in services]),
                       ("requires_of", [mask(s["requires"]) for s in services]),
                       ("uses_of", [mask(uses.get(s["name"], [])) for s in services])):
        out += ["", f"pub fn {fn}(i: u8) -> u64 {{",
                "    " + " else ".join(f"if i == {i}u8 {{ {v} }}" for i, v in enumerate(values) if v != "0u64")
                + " else { 0u64 }", "}"]
    out.append("")
    for label, value in (("SIMPLE_SET", flag(lambda s: s["simple"])),
                         ("ON_DEMAND_SET", flag(lambda s: s["on_demand"])),
                         ("IGNORE_SET", flag(lambda s: s["ignore"])),
                         ("LIMIT_SET", flag(lambda s: s["limit"])),
                         ("PROBED_SET", flag(lambda s: s["probed"])),
                         ("ON_FAILURE_SET", flag(lambda s: s["restart"] == "ON_FAILURE")),
                         ("ALWAYS_SET", flag(lambda s: s["restart"] == "ALWAYS")),
                         ("LATE_SET", mask(late)),
                         ("NEEDS_RETRO", mask(GAME_NEEDS["RETRO"])),
                         ("NEEDS_KIOSK", mask(GAME_NEEDS["KIOSK"]))):
        out.append(f"pub fn {label.lower()}() -> u64 {{ {value} }}")
    early = "kernel/rocknix/stock-root/bird-early.sh"
    out += ["",
            f"pub const READY_LIMIT_MS: u32 = {constant(INIT, r'#define READY_LIMIT_MS (\d+)')}u32;",
            f"pub const ROOT_READY_MS: u32 = {constant(early, r'while \[ \"\$READY\" != yes \] && \[ \"\$COUNT\" -lt (\d+) \]')}u32;",
            f"pub const WATCHDOG_S: u32 = {constant(early, r'^WATCHDOG_SECONDS=(\d+)')}u32;",
            "// payload.py's switch: is the two-lines start in the build?",
            f"pub const TWO_LINES: bool = {'true' if constant('kernel/rocknix/provision/payload.py', r'^TWO_LINES = (\d)') else 'false'};"]
    return "\n".join(out) + "\n"


def main():
    if sys.argv[1:] == ["--marks"]:
        (HERE / "marks.txt").write_text("".join(f"{v}  {k}\n" for k, v in marks().items()))
        return 0
    new = emit()
    if sys.argv[1:] != ["--check"]:
        OUT.write_text(new)
        return 0
    old = dict(reversed(line.split("  ", 1)) for line in (HERE / "marks.txt").read_text().splitlines())
    current = marks()
    changed = [k for k, v in current.items() if old.get(k) != v]
    changed += [f"{k} (unregistered recorded source)" for k in sorted(old.keys() - current.keys())]
    if OUT.read_text() != new:
        changed.append("table.blood (run gen.py and the tests again)")
    for k in changed:
        print(f"changed since the model was written: {k}")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
