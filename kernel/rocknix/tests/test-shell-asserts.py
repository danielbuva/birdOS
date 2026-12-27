#!/usr/bin/env python3
"""A check in a shell test has to be able to fail.

`set -e` passes over every command of an && list but the last, and over a line
that begins with `!`. So `[ a ] && [ b ]` alone on a line only checks b, and
`! grep x file` checks nothing. With `|| false` at the end both do.

test-shell-asserts.py          names such lines in our shell tests
test-shell-asserts.py --fix    repairs them
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
CHECK = r"(?:!\s+)?(?:\[\[?\s|test\s|grep\s|cmp\s|diff\s)"
LIST = re.compile(rf"^\s*{CHECK}.*?&&\s*{CHECK}[^&]*$")
NOT = re.compile(r"^\s*!\s")


def bare(line):
    """The command without the comment or `;;` after it."""
    return re.sub(r"\s+(?:;;.*|#\s.*)$", "", line.rstrip())


def empty_checks(text):
    """The numbers of the lines, from 0, whose failure nobody would see."""
    found, before, here = [], "", None
    for number, line in enumerate(text.split("\n")):
        joined = before.rstrip().endswith(("\\", "&&", "||", "|"))
        before = line
        if here is not None:
            if line.strip() == here:
                here = None
            continue
        start = re.search(r"<<-?\s*(['\"]?)(\w+)\1", line)
        if start and "<<<" not in line:
            here = start.group(2)
        code = bare(line)
        # The last command of a program in quotes gives its result to whoever runs it.
        if joined or "||" in code or code.endswith(("\\", "&&", "|", "then", "do", "{", "(", ']"', "]'")):
            continue
        if NOT.match(code) or LIST.match(code):
            found.append(number)
    return found


def tests():
    names = subprocess.run(["git", "-C", ROOT, "ls-files", "*.sh"], check=True,
                           capture_output=True, text=True).stdout.split()
    return [ROOT / name for name in names
            if "/tests/" in name or re.search(r"(^|/)(test|check)-[^/]*$", name)]


def main():
    sample = "[ a ] && [ b ]\n! grep x f\n[ a ] && [ b ] || false\nif [ a ] && [ b ]; then\n[ a ] && rm f\n" \
        "cat <<E\n! no code\nE\ncmp a b && ! grep c d\n"
    assert empty_checks(sample) == [0, 1, 8], empty_checks(sample)
    bad = 0
    for path in tests():
        text = path.read_text()
        lines, numbers = text.split("\n"), empty_checks(text)
        if numbers and "--fix" in sys.argv:
            for number in numbers:
                code = bare(lines[number])
                if code.count("'") % 2 or code.count('"') % 2:
                    sys.exit(f"{path.relative_to(ROOT)}:{number + 1}: text goes on in the next line, by hand")
                lines[number] = code + " || false" + lines[number][len(code):]
            path.write_text("\n".join(lines))
        elif numbers:
            bad += len(numbers)
            for number in numbers:
                print(f"{path.relative_to(ROOT)}:{number + 1}: {lines[number].strip()[:100]}")
    if bad:
        sys.exit(f"FAIL {bad} checks could not fail. Repair: {sys.argv[0]} --fix")
    print("PASS every check in our shell tests can fail")


if __name__ == "__main__":
    main()
