#!/usr/bin/env python3
"""cores.sh as one emulator sees it.

usage: core-recipe.py CORES_SH CORE

Prints cores.sh without what CORE never runs: other emulators' case arms, "if" blocks,
functions, patches and switches. cores.sh builds each emulator with exactly this text, and
changed-steps.py --core-keys puts it into the emulator's key, so a part that is left out
here can't change a build that was kept. Anything written in a way this doesn't know stays
in, which only builds an emulator again that need not have been.
"""
from fnmatch import fnmatchcase
import re
import sys

# The variable that names the emulator, where a function doesn't call it $core.
NAMED_1 = "cores_build_source_edits"
IF = re.compile(r'( *)if \[\[ (\$core = \w+(?: \|\| \$core = \w+)*) \]\](?: && \(\( \w+ \)\))?; then(.*)')
DISCS = re.compile(r'( *)if \[\[ " \$cores_with_discs " = \*" \$core "\* \]\]; then(.*)')
FUNCTION = re.compile(r"(\w+)\(\) ([{(])(.*)")


def cases(lines, core):
    """Keep the arm that each "case" over the emulator takes."""
    out, at, function = [], 0, ""
    while at < len(lines):
        line = lines[at]
        if found := FUNCTION.match(line):
            function = found[1]
        head = re.fullmatch(r'( *)case "\$(core|1)" in', line)
        if not head or head[2] == "1" and function != NAMED_1:
            out.append(line)
            at += 1
            continue
        indent = head[1]
        end = lines.index(indent+"esac", at+1)
        arms = []
        for body in lines[at+1:end]:
            start = re.match(indent+r" {4}([\w*?|]+)\)", body)
            if start:
                arms.append((start[1].split("|"), [body]))
            elif not arms or body.startswith(indent+"    ") and not body.startswith(indent+"     "):
                sys.exit(f"core-recipe.py: not an arm of a case: {body}")
            else:
                arms[-1][1].append(body)
        if any(not body[-1].endswith(";;") for _, body in arms[:-1]):
            sys.exit(f"core-recipe.py: an arm without its end in the case at line: {line}")
        for patterns, body in arms:
            if any(fnmatchcase(core, p) for p in patterns):
                if not body[-1].endswith(";;"):
                    body = [*body, indent+"        ;;"]
                out += [line, *cases(body, core), indent+"esac"]
                break
        at = end+1
    return out


def conditions(lines, core, discs):
    """Drop "if" blocks without an "else" that ask for another emulator."""
    out, at = [], 0
    while at < len(lines):
        line = lines[at]
        found = IF.fullmatch(line)
        other = found and core not in re.findall(r"= (\w+)", found[2])
        if not found and (found := DISCS.fullmatch(line)):
            other = core not in discs
        if other:
            indent, rest = found[1], found[found.lastindex]
            if rest:
                if rest.endswith("; fi") and " else " not in rest:
                    at += 1
                    continue
            elif indent+"fi" in lines[at+1:]:
                end = lines.index(indent+"fi", at+1)
                if not any(re.match(indent+r"(else|elif)\b", x) for x in lines[at+1:end]):
                    at = end+1
                    continue
        out.append(line)
        at += 1
    return out


def functions(lines):
    """[(name, first line, line after the last)] of the functions that start at the margin."""
    found, at = [], 0
    while at < len(lines):
        head = FUNCTION.match(lines[at])
        if not head:
            at += 1
            continue
        close = {"{": "}", "(": ")"}[head[2]]
        end = at+1 if head[3].endswith(close) else lines.index(close, at+1)+1
        found.append((head[1], at, end))
        at = end
    return found


def recipe(text, core):
    lines = [x for x in text.splitlines() if x.strip() and not x.lstrip().startswith("#")]
    listed = re.search(r'^cores_with_discs="([^"]*)"', "\n".join(lines), flags=re.M)
    discs = listed[1].split() if listed else []
    lines = conditions(cases(lines, core), core, discs)
    text = "\n".join(lines)+"\n"
    text = re.sub(r'^cores_with_discs="[^"]*"', f'cores_with_discs="{core if core in discs else ""}"', text, flags=re.M)
    asked = set(re.findall(r"\blight ([\w-]+)", text))
    text = re.sub(r'^light_changes="([^"]*)"', lambda m: 'light_changes="%s"' % " ".join(
        w for w in m[1].replace("\\\n", " ").split() if w in asked), text, flags=re.M)
    # light() prepares two files for patches of its own; other emulators' lines go.
    text = re.sub(r"^ +([\w-]+)\) sed .* ;;\n", lambda m: m[0] if m[1] in asked else "", text, flags=re.M)
    text = re.sub(r'^( +)case "\$1" in\n\1esac\n', "", text, flags=re.M)
    # Functions nobody left calls, then settings nobody left reads.
    while True:
        lines = text.splitlines()
        for name, first, end in functions(lines):
            rest = "\n".join(lines[:first]+lines[end:])
            if name not in ("setup", "one") and not re.search(rf"(?<![\w-]){name}(?![\w(-])", rest):
                text = "\n".join(lines[:first]+lines[end:])+"\n"
                break
        else:
            break
    for name in re.findall(r"^(\w+)=", text, flags=re.M):
        if len(re.findall(rf"\b{name}\b", text)) == 1:
            text = re.sub(rf'^{name}=(?:"[^"]*"|\S*)\n', "", text, flags=re.M)
    return text


if __name__ == "__main__":
    if len(sys.argv) != 3 or not re.fullmatch(r"\w+", sys.argv[2]):
        sys.exit(__doc__.split("\n\n")[1])
    sys.stdout.write(recipe(open(sys.argv[1]).read(), sys.argv[2]))
