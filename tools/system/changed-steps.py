#!/usr/bin/env python3
"""Which steps of release.sh have to run again, because a file they read has changed.

usage: changed-steps.py BUILT [NOW]
       changed-steps.py --check NOW STEP=BUILT ...
       changed-steps.py --core-keys COMMIT BASE
       changed-steps.py --part PART BUILT NOW

No step after the base notices that a recipe changed since its output was made: the system
step packs whatever is in the volume (docs/SOURCE_SYSTEM_HANDOFF.md#reuse-before-rebuilding).
BUILT is the commit the outputs in the volume come from, the oldest one if they come from
several. Prints the steps to run and one changed file as the reason for each. --check is for
release.sh, with the commit each step was built from. It exits 1 if one of them is out of date.

A container sees only what build.sh mounts, so other files can't matter to a step. For a
mounted file the names in the recipes are followed, from script to patch to header, in both
commits. A mounted file that no recipe names counts as read by every step that uses its mount. The system
and sign steps always run, so files only they read are not listed.

--part is for one of providers, port-libs and reader, which release.sh can build alone. It exits
1 if the base, a file that PART reads, or a file that none of the three is known to read differs.

A line of build.sh that is one arm of a case over the command, such as "dsperate) ... ;;", counts
only for the step of that command, and a comment or a container's label for none.

--core-keys prints every emulator with a key over all that goes into it at COMMIT, BASE
being the commit of the base it is compiled with. release.sh keeps an emulator whose key is
the one it was built with.
"""
from fnmatch import filter as fnmatch
from pathlib import Path
import difflib
import hashlib
import importlib.util
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SYSTEM = "tools/system/"
# What each step starts from. The base's part of compose.sh is read on its own.
RECIPES = {"base": ["armhf.mk", "rg34xx_sp_defconfig", "armhf_defconfig"],
           "boot": ["firmware.sh", "kernel.sh", "start.sh", "early.sh", "boot.sources", "Boot.Dockerfile"],
           "cores": ["cores.sh", "cores.lock"],
           "apps": ["apps.sh", "armhf.sh", "armhf.sources", "clients.py", "check-stop.c", "check-handover.py", "check-pairs.py",
                    "check-song.py", "check-load.c", "check-load.py", "check-files.c", "check-files.py", "check-refuse.py"],
           "providers": ["providers.sh", "port-libs.sh", "reader.sh", "providers.sources", "reader.sources",
                         "compat.lock", "compat.tsv", "x86.tsv"],
           "dsperate": ["dsperate.sh", "dsperate.sources"],
           "system": ["image.sh", "console.sh", "prune.sh", "alpha-parts.py", "check-parts.sh"]}
FOLDERS = {"boot": ["kernel/uboot-fast/"], "dsperate": ["tools/dsperate/"]}  # Read as a whole.
STEPS = [step for step in RECIPES if step != "system"]
# Versions of a file that give every step the same outputs as an older one: {blob: the older blob}.
# Such a change sends no step round again and leaves every emulator's key as it was. Only for an edit
# of how a step is run. The next edit of the file counts as any other.
SAME = {"60787d7535efde83258e4f3ad076604ae3cd5963": "dea5be370c1a0f054c0bb94c1ba33548fd133135",   # compose.sh: the volume's lock is shared
        "89bd30d93695751880d878604f0a6a7c65f404d1": "4350af9f0ffc24cfc1204d90883687e5d3d254cf"}   # build.sh: says what was not downloaded
# The commands of build.sh that each step runs. Any other command belongs to system or to a person.
COMMANDS = {"base": "base armhf", "boot": "firmware kernel early start", "cores": "cores", "apps": "apps-armhf apps clients saves",
            "providers": "providers port-libs reader", "dsperate": "dsperate"}
# What each part of the providers step starts from.
PARTS = {"providers": ["providers.sh", "providers.sources"],
         "port-libs": ["port-libs.sh", "providers.sources", "compat.lock", "compat.tsv", "ports.sha256"],
         "reader": ["reader.sh", "reader.sources", "reader.patch"]}
# These run every step, or choose what a step sees.
EVERY = {SYSTEM+"build.sh", SYSTEM+"compose.sh", SYSTEM+"sources"}
# Only the guests that start the finished kernel and SYSTEM read these. cores.sh runs "check-$core.py" for
# three emulators, and "run" and "boot" are words there too.
GUEST = {SYSTEM+name for name in ("check-boot.py", "check-system.py", "check-run.py", "check-behind-menu.py", "check-scope.py")}
# Read on the host, by the system and sign steps, by a trial or by a person. Only looked at when no
# recipe of an earlier step names the file.
STOCK = "kernel/rocknix/stock-root/"
HOST = re.compile("|".join([
    re.escape(SYSTEM)+r"(?:release|own-build|prebuild|trial|trial-setup|trial-early|headset-trial)\.sh", re.escape(SYSTEM)+r"(?:check-start-lists\.py|sum-check\.c)",
    re.escape(SYSTEM)+r"(?:changed-steps|small-fix|card|small_tree|updates|profile_updates|version|source-bundle|trial|check-update-path|release_inputs)\.py",
    re.escape(SYSTEM)+r".*(?:-source-review\.json|\.md)", re.escape(SYSTEM)+r"(?:state-formats|load-map.*)\.tsv",
    re.escape(STOCK)+r"(?:supervisor\.sh|first-frame-prep\.sh|post-flash\.sh|extlinux\.conf|run-content\.sh|bird-network\.sh|bird-(?:wait-tf1|early-init|hand-over)\.c)",
    r"kernel/rocknix/provision/.*", r"kernel/(?:uboot-fast|bird-boot)/(?:check/.*|.*\.md)", r"apps/.*\.md"]))


def git(*args, **more):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, **more).stdout


class Tree:
    """One commit: the files the containers see, and which steps lead to each."""

    def __init__(self, commit):
        self.commit = commit
        names = git("ls-tree", "-r", "--name-only", commit, text=True).splitlines()
        build = self.text(SYSTEM+"build.sh")
        # `for name in A B; do ... $name ...` hands over several files.
        build = re.sub(r'for name in ([\w. -]+); do\n(.*?)\n\s*done', lambda m: "\n".join(
            m[2].replace("$name", name) for name in m[1].split()), build, flags=re.S)
        self.mounts = {there: here.rstrip("/") for here, there in re.findall(r'\$repo/([^":]+):(/[^":]+):ro', build)}
        self.mounts["/recipe"] = SYSTEM.rstrip("/")
        mounts = list(self.mounts.values())
        if len(mounts) < 20:
            sys.exit("changed-steps.py no longer understands build.sh's mounts")
        folders = tuple(m.rstrip("/")+"/" for m in mounts)+(SYSTEM,)
        # No step reads the drawing lab. Its scripts and headers have names that recipes use too.
        self.seen = {n for n in names if (n in mounts or n.startswith(folders)) and "/tests/" not in n
                     and not n.startswith("tools/dsperate/lab/")}
        self.byname, self.inside = {}, {}
        for name in self.seen:
            *folders, base = name.split("/")
            self.byname.setdefault(base, set()).add(name)
            for at in range(1, len(folders)+1):
                self.inside.setdefault("/".join(folders[:at]), set()).add(name)
        self.texts = self.read(sorted(self.seen))
        self.words = {}
        self.steps, self.users = {}, {}
        for step, recipes in RECIPES.items():
            first = {SYSTEM+r for r in recipes} & self.seen
            first |= {n for n in self.seen for folder in FOLDERS.get(step, ())
                      if n.startswith(folder) and not n.endswith(".md")}
            if step == "base":
                head = self.text(SYSTEM+"compose.sh").split("make -s show-info")[0]
                first |= self.named("compose.sh", "\n".join(x for x in head.splitlines() if "exec " not in x))
            reached = self.follow(first - EVERY)
            for name in reached:
                self.steps.setdefault(name, set()).add(step)
            # What no recipe names could still be read by a step that uses its mount at all.
            text = "\n".join(self.texts[n] for n in reached if n.endswith((".sh", ".py")))
            for there, here in self.mounts.items():
                if there == "/recipe" or re.search(re.escape(there)+r"(?![\w-])", text):
                    self.users.setdefault(here, set()).add(step)

    def text(self, name):
        return git("show", f"{self.commit}:{name}").decode("utf-8", "replace")

    def read(self, names):
        """The words of many files in one go. Pictures and other data name nothing."""
        data = git("cat-file", "--batch", input="".join(f"{self.commit}:{n}\n" for n in names).encode())
        texts, at = {}, 0
        for name in names:
            end = data.index(b"\n", at)
            size = int(data[at:end].split()[-1])
            body = data[end+1:end+1+size]
            texts[name] = body.decode("utf-8", "replace")
            at = end+size+2
        return texts

    def named(self, name, text):
        """The mounted files that one file hands to its step. Comments, lists and pages name nothing."""
        folder, _, base = name.rpartition("/")
        end = base.rpartition(".")[2]
        if end in ("c", "h", "cpp", "S", "s", "ld", "dtso", "patch"):
            return set().union(*(self.byname.get(word.rsplit("/", 1)[-1], ()) for word in re.findall(
                r'^[ +]?\s*[#.]\s*inc\w+\s*"([^"]+)"', text, flags=re.M)))
        text = re.sub(r"^\s*#.*", "", text, flags=re.M)
        if end == "py":
            words = {w+".py" for w in re.findall(r"^\s*(?:import|from)\s+(\w+)", text, flags=re.M)}
            words |= set(re.findall(r"""["'/]([\w.-]+\.\w+)["']""", text))
            return {f"{folder}/{w}" for w in words} & self.seen
        if end not in ("sh", "mk", "awk", "lua") and not base.endswith("Dockerfile"):
            return set()
        found, loose = set(), set()
        known = set(re.findall(r"[\w-]+", text+self.texts.get(SYSTEM+"cores.lock", "")))
        for word in set(re.findall(r"[\w./$*{}+@-]+", text)):
            path = re.sub(r"\$\{[^}]*\}?|\$\w+", "$", word).strip("{}")
            head, slash, tail = path.rpartition("/")
            shape = tail.replace("$", "*").strip("{}")
            stem, dot, last = shape.rpartition(".")
            where = next((self.mounts[m]+path[len(m):] for m in sorted(self.mounts, key=len, reverse=True)
                          if path == m or path.startswith(m+"/")), None)
            if where and where in self.inside and where not in self.mounts.values():
                found |= self.inside[where]  # A folder below a mount is read as a whole.
            if "*" in shape and len((stem if dot else shape).replace("*", "")) < 4:
                if dot and last and "*" not in last and last not in ("sh", "py"):
                    loose.add("."+last)
                continue
            if where:
                near = [where.rpartition("/")[0]+"/"]
            elif slash and "$" in head:
                near = [""]     # "$recipe/name": the folder is not known here.
            elif slash or last in ("sh", "py"):
                continue        # Another tree's file, or a program that is only mentioned.
            else:
                near = [SYSTEM]  # A name in a list.
            named = [shape] if shape in self.byname else []
            if "*" in shape:
                # "check-$core.py": those whose missing piece is a word here or in the list of
                # emulators. All of them if none is.
                every = fnmatch(self.byname, shape)
                piece = re.compile(re.escape(shape).replace(r"\*", "(.*)"))
                named = [n for n in every if all(p in known for p in piece.fullmatch(n).groups())] or every
            for one in named:
                found |= {n for n in self.byname[one] if n.startswith(tuple(near))}
        # "$file.patch" with the names elsewhere in the text, without their end.
        for end in loose:
            for word in set(re.findall(r"[\w-]+", text)):
                found |= {n for n in self.byname.get(word+end, ()) if n.startswith(SYSTEM)}
        return found

    def readers(self, name):
        """The steps that read this file, or that could, if no recipe names it."""
        if name in GUEST or name not in self.steps and HOST.fullmatch(name):
            return set()
        if name in EVERY or name not in self.steps:
            return set().union(*(steps for here, steps in self.users.items()
                                 if name == here or name.startswith(here+"/"))) - {"base"}
        return self.steps[name]

    def follow(self, first):
        done, open_ = set(), set(first)
        while open_:
            name = open_.pop()
            done.add(name)
            if name not in self.words:
                self.words[name] = self.named(name, self.texts[name]) - EVERY
            open_ |= self.words[name] - done
        return done


TREES = {}


def at(commit):
    commit = git("rev-parse", "--verify", commit+"^{commit}", text=True).strip()
    if commit not in TREES:
        TREES[commit] = Tree(commit)
    return TREES[commit]


def build_steps(old, new):
    """The steps that a change of build.sh can matter to, or None for all of them."""
    lines = [[x for x in re.sub(r" \$\{BIRD_PREBUILD:\+--label [\w.-]+\}", "", text).splitlines()
              if x.strip() and not x.lstrip().startswith("#")] for text in (old, new)]
    known = set(re.findall(r"[\w-]+", " ".join(COMMANDS.values())))
    known |= {w for x in lines[1] for w in re.findall(r"\b(?:system|fetch|check)[\w-]*", x)}
    steps = set()
    for tag, a, b, c, d in difflib.SequenceMatcher(None, *lines, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for line in lines[0][a:b]+lines[1][c:d]:
            arm = re.fullmatch(r"\s*([\w|-]+)\) .*;;", line)
            if not arm or not set(arm[1].split("|")) <= known:
                return None
            steps |= {step for step, names in COMMANDS.items() if set(arm[1].split("|")) & set(names.split())}
    return steps


def part_changed(part, built, now):
    """True if PART of the providers step has to be built again."""
    found = changed(built, now)
    if "base" in found:
        return True
    reads = {}
    for tree in (at(built), at(now)):
        for name, recipes in PARTS.items():
            others = {SYSTEM+r for n, rs in PARTS.items() for r in rs if n != name} - {SYSTEM+r for r in recipes}
            done, open_ = set(), {SYSTEM+r for r in recipes} & tree.seen
            while open_:
                one = open_.pop()
                done.add(one)
                if one not in tree.words:
                    tree.words[one] = tree.named(one, tree.texts[one]) - EVERY
                open_ |= tree.words[one] - done - others
            reads.setdefault(name, set()).update(done)
    for name in found.get("providers", []):
        owners = {p for p, files in reads.items() if name in files}
        if not owners or part in owners:
            return True
    return False


def blobs(commit):
    """{file: its blob, or the one that SAME says it stands for}."""
    found = dict(row.split("\t", 1)[::-1] for row in git("ls-tree", "-r", commit, text=True).splitlines())
    return {name: "100644 blob "+SAME.get(row.split()[2], row.split()[2]) if row.split()[1] == "blob" else row
            for name, row in found.items()}


def changed(built, now):
    """{step: [files]} for the steps before system, whose files differ between two commits."""
    old, new = at(built), at(now)
    result = {}
    before, after = blobs(old.commit), blobs(new.commit)
    for name in git("diff", "--name-only", "--no-renames", old.commit, new.commit, text=True).splitlines():
        if name not in old.seen | new.seen or before.get(name) == after.get(name):
            continue
        # The base has its own check in compose.sh, which wants a new volume.
        steps = set().union(*(tree.readers(name) for tree in (old, new) if name in tree.seen))
        if name == SYSTEM+"build.sh" and name in old.seen & new.seen:
            only = build_steps(old.text(name), new.text(name))
            steps = steps if only is None else steps & only
        for step in steps - {"system"}:
            result.setdefault(step, []).append(name)
    # The checks of saves are in this step, and start the emulators.
    if "cores" in result and "apps" not in result:
        result["apps"] = result["cores"]
    return result


def core_keys(commit, base, files=None):
    """{emulator: a hash of all that goes into it}, with BASE naming the compiler and libraries.

    A kept emulator with the same key is the one a build would make now. Its key holds what
    cores.sh is to it (core-recipe.py), its sources' rows of the lock file, and every file
    that this text names, followed as for the steps. A file that no recipe names counts for
    no emulator, unlike for a step (test-core-recipe.py holds each one's programs to its key).
    """
    tree = at(commit)
    spec = importlib.util.spec_from_file_location("core_recipe", Path(__file__).with_name("core-recipe.py"))
    slicer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(slicer)
    ids = blobs(tree.commit)
    script, lock = SYSTEM+"cores.sh", SYSTEM+"cores.lock"
    text, rows = tree.text(script), [row.split() for row in tree.text(lock).splitlines()]
    # The whole script would bring every emulator's patches back. The lock counts by its rows,
    # and the slicer by what it prints.
    apart = {script, lock, SYSTEM+"core-"+"recipe.py"}
    files, keys = {} if files is None else files, {}
    for core in (row[1] for row in rows if row[3] == "."):
        own = slicer.recipe(text, core)
        named = re.sub(r"\$\{core\}|\$core\b", core, own)
        reached, open_ = set(), (tree.named(script, named) | EVERY) - apart
        while open_:
            name = open_.pop()
            reached.add(name)
            if name not in EVERY:
                if name not in tree.words:
                    tree.words[name] = tree.named(name, tree.texts[name]) - EVERY
                open_ |= tree.words[name] - reached - apart
        # The disc code is read as a whole.
        if any(n.startswith(SYSTEM+"disc/") for n in reached):
            reached |= {n for n in tree.seen if n.startswith(SYSTEM+"disc/")}
        parts = [base, own, *(" ".join(row) for row in rows if row[1] == core),
                 *(f"{name} {ids[name]}" for name in sorted(reached | {SYSTEM+"Dockerfile"}))]
        files[core] = reached
        keys[core] = hashlib.sha256("\0".join(parts).encode()).hexdigest()
    return keys


def main(args):
    if args[:1] == ["--check"] and len(args) > 2:
        stale = 0
        for step, built in (a.split("=", 1) for a in args[2:]):
            files = changed(built, args[1]).get(step) if built else ["nothing says what it was built from"]
            if files:
                print(f"{step} is out of date: {files[0]}" + (f" and {len(files)-1} more" if files[1:] else ""))
                stale = 1
        return stale
    if args[:1] == ["--part"] and len(args) == 4 and args[1] in PARTS:
        return int(part_changed(*args[1:]))
    if args[:1] == ["--core-keys"] and len(args) == 3:
        for core, key in core_keys(*args[1:]).items():
            print(core, key)
        return 0
    if len(args) not in (1, 2) or args[0].startswith("-"):
        sys.exit(__doc__.split("\n\n")[1])
    result = changed(args[0], args[1] if args[1:] else "HEAD")
    for step in STEPS:
        if step in result:
            files = result[step]
            print(f"{step:10} {len(files):3} changed, {', '.join(files[:3])}{' ...' if files[3:] else ''}")
    print("system     always")
    if "base" in result:
        print("The base has changed: a new pair of volumes, and every step.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
