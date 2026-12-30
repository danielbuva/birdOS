#!/usr/bin/env python3
"""An emulator built from core-recipe.py's text is built as from the whole cores.sh.

Every emulator's steps run twice, from the whole script and from its own, with every program
a stand-in that only writes down how it was called. Once as the switches are, and once with
all of them on. And every file of the repository that a run touches has to be in the
emulator's key (changed-steps.py --core-keys), or a kept build could miss a change to it.
"""
from pathlib import Path
import importlib.util
import re
import subprocess
import sys
import tempfile

system = Path(__file__).resolve().parents[3]/"tools/system"
plain = (system/"cores.sh").read_text()
on = re.sub(r"^((?:saturn|n64|mgba)_\w+)=0$", r"\1=1", plain, flags=re.M)
assert on != plain
cores = [row.split()[1] for row in (system/"cores.lock").read_text().splitlines() if row.split()[3] == "."]

STUBS = r'''
real_mkdir=$(type -P mkdir)
command_not_found_handle() {
    local line
    printf -v line '%q ' "$@"
    case $1 in
        make) line+=" | ${CFLAGS-} | ${CXXFLAGS-} | ${LDFLAGS-}"
              "$real_mkdir" -p "$TOP/built"; : >"$TOP/built/so" ;;
        find) [[ $* != *-name*.so* ]] || echo "$TOP/built/so"; [[ $* != *.gcda* ]] || echo counts ;;
        cmp|sha256sum) [[ ${!#} != - ]] || while read -r _; do :; done ;;
        grep|sort) [[ -t 0 || $* == */* ]] || while read -r _; do :; done ;;
        stat) echo 784 ;;
        timeout) [[ $* != *observe* ]] || echo pictures ;;
        python3) [[ $* != *compile_commands* && ${2-} != -c ]] || echo -DX ;;
    esac
    # In one write: the two sides of a pipe log at the same time.
    echo "$line" >>"$LOG"
}
function /usr/bin/python3 { command_not_found_handle python3 "$@"; }
function /lib/ld { command_not_found_handle ld "$@"; }
mkdir() { echo "mkdir $*" >>"$LOG"; "$real_mkdir" "$@"; }
test() { echo "test $*" >>"$LOG"; }
awk() { command_not_found_handle awk "$@"; }
'''


def trace(script, core, top):
    log = top/"log"
    log.write_text("")
    # /recipe is where a container has tools/system, and some patches are read from there.
    here = top/"script.sh"
    here.write_text(script.read_text().replace("/recipe/", f"{system}/"))
    # The real preparing of the sources, which reads the real lock file.
    run = f'''
. {here}
{STUBS}
TOP={top} LOG={log}
eval "real_$(declare -f cores_prepare_source)"
cores_prepare_source() {{ "$real_mkdir" -p deps/inih backends/platform/libretro/scripts; real_cores_prepare_source "$1" {system} "${{@:3}}"; }}
PATH=/nothing
"$real_mkdir" -p "$TOP/w/info" "$TOP/w/games" "$TOP/cores"
base=$TOP/cores work=$TOP/w arch=aarch64 prefix=cross- CC=cross-gcc CXX=cross-g++ AR=cross-ar RANLIB=cross-ranlib STRIP=cross-strip
CFLAGS=-O2 CXXFLAGS=-O2 BUILD_SYSROOT=/sysroot lib=/lib loader=(/lib/ld) o3=(-O3)
# Drain the pipe before supplying one object. A closed reader can stop a
# stand-in at its first write, before it records the command.
mapfile() {{
    local line
    while IFS= read -r line; do :; done
    eval "${{!#}}=(object)"
}}
one {core}
'''
    done = subprocess.run(["bash", "-c", run], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    text = log.read_text().replace(str(top), "TOP")
    text += done.stderr.replace(str(top), "TOP")
    assert done.returncode == 0, f"{core} from {script.name}: {done.returncode}\n{done.stderr[-2000:]}\n{text[-2000:]}"
    return text


spec = importlib.util.spec_from_file_location("changed_steps", system/"changed-steps.py")
steps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(steps)
# The tracked files as they are, committed or not.
now = steps.git("stash", "create", text=True).strip() or "HEAD"
keyed = {}
assert sorted(steps.core_keys(now, "base", keyed)) == sorted(cores)
# PATH is deliberately empty during the trace. The shell must dispatch
# unknown programs (including sha256sum) to the recording function.
if subprocess.run(["bash", "-c", 'command_not_found_handle() { [[ $1 == probe ]]; }; PATH=/nothing; probe'],
                  capture_output=True).returncode:
    print("SKIP: recipe tracing needs Bash command_not_found_handle")
    raise SystemExit(77)
apart = {"cores.sh", "cores.lock", "core-recipe.py"}


def touched(text):
    """The repository's files in what a run said."""
    found = re.findall(rf"(?:{re.escape(str(system))}|(?<![\w/])/recipe)/([\w.+/-]*\w)", text)
    found = {f"tools/system/{name}" for name in found if (system/name).is_file() and name not in apart}
    return found | set(re.findall(r"(?<![\w.])/(tools/a53/[\w.-]+\.\w+)", text))


failed, unkeyed = [], []
with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    for name, text in (("plain", plain), ("on", on)):
        whole = folder/f"{name}.sh"
        whole.write_text(text)
        for core in cores:
            own = folder/f"{name}-{core}.sh"
            own.write_bytes(subprocess.run([sys.executable, "-B", str(system/"core-recipe.py"), str(whole), core],
                                           check=True, capture_output=True).stdout)
            seen, raw = [], []
            for script in (whole, own):
                top = folder/f"run-{name}-{core}-{script.stem}"
                top.mkdir()
                # Sorted: the two sides of a pipe write in either order. Nothing here can reorder a recipe.
                said = trace(script, core, top).replace(f"run-{name}-{core}-{script.stem}", "RUN")
                seen.append("".join(sorted(said.splitlines(True))))
                raw.append(said)
            if name == "plain" and touched(raw[1])-keyed[core]:
                unkeyed.append(f"{core}: {sorted(touched(raw[1])-keyed[core])}")
            assert "make " in seen[0], f"{core}: nothing was built\n{seen[0]}"
            if seen[0] != seen[1]:
                import difflib
                failed.append(f"{name} {core}\n"+"".join(difflib.unified_diff(
                    seen[0].splitlines(True), seen[1].splitlines(True)))[:1500])
assert not failed, f"{len(failed)} differ:\n"+"\n".join(failed[:5])
assert not unkeyed, "read by a build and not in its key:\n"+"\n".join(unkeyed)
print(f"core recipe: PASS, {len(cores)} emulators, switches as they are and all on")
