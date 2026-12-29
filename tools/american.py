#!/usr/bin/env python3
"""Find British spellings in text people read (docs/WORDING.md).

`python3 -B tools/american.py` lists them, `--fix` rewrites them.
Read: public Markdown outside code, pages, the menu and app tables, the keys of
the translation tables, and string literals in shipped programs. Not read:
comments, names in code, saved files, settings keys and translations.
"""
import io
import json
import pathlib
import re
import subprocess
import sys
import tokenize

ROOT = pathlib.Path(__file__).resolve().parent.parent

# British stem -> American. A pattern keeps what follows it.
WORDS = [
    (r"colour", "color"), (r"favourite", "favorite"), (r"\bgrey", "gray"), (r"\bcentred\b", "centered"),
    (r"\bcentring\b", "centering"), (r"\bcentre", "center"), (r"\blicence", "license"), (r"catalogued", "cataloged"),
    (r"cataloguing", "cataloging"), (r"catalogue", "catalog"), (r"customis", "customiz"),
    (r"organis(?!m)", "organiz"), (r"recognis", "recogniz"), (r"initialis", "initializ"),
    (r"synchronis", "synchroniz"), (r"optimis(?!m|t)", "optimiz"), (r"minimis(?!m|t)", "minimiz"),
    (r"maximis", "maximiz"), (r"summaris", "summariz"), (r"authoris", "authoriz"), (r"prioritis", "prioritiz"),
    (r"memoris", "memoriz"), (r"categoris", "categoriz"), (r"personalis", "personaliz"),
    (r"specialis(?!t)", "specializ"), (r"apologis", "apologiz"), (r"behaviour", "behavior"),
    (r"neighbour", "neighbor"), (r"flavour", "flavor"), (r"honour", "honor"), (r"\bharbour\b", "harbor"),
    (r"humour", "humor"), (r"\blabour", "labor"), (r"\brumour\b", "rumor"), (r"\barmour", "armor"),
    (r"\banalyse(?=\b|d\b|r)", "analyze"), (r"\banalysing", "analyzing"), (r"\bmetre(?=s?\b)", "meter"),
    (r"\blitre", "liter"), (r"theatre", "theater"), (r"\bfibre", "fiber"), (r"\bcancell(?=ed|ing)", "cancel"),
    (r"\btravell", "travel"), (r"\blabell", "label"), (r"\bmodell(?=ed|ing|er)", "model"),
    (r"\blevell", "level"), (r"\bprogramme(?=s?\b)", "program"), (r"\btyre", "tire"), (r"\bkerb", "curb"),
    (r"\bmould", "mold"), (r"\bwhilst\b", "while"), (r"\bamongst\b", "among"), (r"\blearnt\b", "learned"),
    (r"\bspelt\b", "spelled"), (r"jewellery", "jewelry"), (r"pyjamas", "pajamas"), (r"\bstorey", "story"),
    (r"\bsceptic", "skeptic"), (r"artefact", "artifact"), (r"judgement", "judgment"), (r"\bageing\b", "aging"),
    (r"\bfulfil\b", "fulfill"), (r"\bdefence", "defense"), (r"\boffence", "offense"),
    (r"\bpractis(?=e|ing)", "practic"), (r"\btowards\b", "toward"), (r"\bafterwards\b", "afterward"),
    (r"\bforwards\b", "forward"), (r"\bbackwards\b", "backward"), (r"\banticlockwise\b", "counterclockwise"), (r"\bdownwards\b", "downward"), (r"\bupwards\b", "upward"),
]
# A date written day first: "25 December 2026" is "December 25, 2026" here.
DATE = re.compile(r"\b([0-3]?\d) (January|February|March|April|May|June|July|August|September|October|November|December)"
                  r"\b( 20\d\d\b)?")
ANY = re.compile("|".join(f"(?:{a})" for a, _ in WORDS), re.I)
# What each pattern begins with. A text without any of these needs no slow look.
STEMS = [re.match(r"(?:\\b)?([a-z]+)", british)[1] for british, _ in WORDS]
FORMS = [(re.compile(british, re.I), plain) for british, plain in WORDS]
# Names that are spelled as their owners spell them.
NAMES = ("Rumours - Fleetwood Mac", "harbourmaster", "Harbourmaster", "HarbourMaster", "LICENCE.",
         "info/catalogue", '"Favourites"')  # folders and lists of other systems, which the installer reads

PROGRAMS = ("apps/", "launcher/", "tools/system/", "converter/", "configurator/", "site/", "firmware/",
            "kernel/rocknix/provision/", "tools/flock/package.py", "tools/words.py", "tools/es-theme/", "bird-",
            "generate-launcher-menu.py")
SKIP = re.compile(r"(^|/)tests?/|(^|/)test[-_][^/]*$|_test\.go$|\.generated\.|^tools/american\.py$|source-review\.json$"
                  r"|^docs/loader-web/|^site/codes\.json$|(^|/)check[-_/][^/]*")


def may_be_british(text):
    folded = text.casefold()
    return any(stem in folded for stem in STEMS)


def american(text):
    """`text` with American spelling, its capitals kept."""
    held = []
    for name in NAMES:
        while name in text:
            text = text.replace(name, f"\0{len(held)}\0", 1)
            held.append(name)

    def one(match):
        word = match.group(0)
        for british, plain in FORMS:
            # match in place, so that what follows the stem is seen
            if british.match(match.string, match.start()):
                if word.isupper():
                    return plain.upper()
                return plain[0].upper() + plain[1:] if word[0].isupper() else plain
        return word

    if may_be_british(text):
        text = ANY.sub(one, text)
    text = DATE.sub(lambda m: f"{m[2]} {m[1]}" + (f",{m[3]}" if m[3] else ""), text)
    for i, name in enumerate(held):
        text = text.replace(f"\0{i}\0", name)
    return text


def read_by_people(string):
    """A literal that is a text, not a name: words with spaces, or one capitalized word."""
    bare = string.strip("\"'` \n")
    if "=" in bare and not re.search(r"<\w", bare):
        return False  # log lines and key=value
    if "/" in bare and not re.search(r"\s", bare):
        return False  # a path, which another system may spell its own way
    return " " in bare or bare[:1].isupper() or bare == "colourful"


def apart(text, keep, change):
    """`change` applied to what `keep` does not match."""
    out, at = [], 0
    for match in keep.finditer(text):
        out += [change(text[at:match.start()]), match.group(0)]
        at = match.end()
    return "".join(out + [change(text[at:])])


MD_KEEP = re.compile(r"^(```|~~~).*?^\1[^\n]*$|`[^`]*`|\]\([^)#]*(?=[)#])|https?://[^\s)>]+|<[^>\n]*>", re.M | re.S)
C_TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'', re.S)
JS_TOKEN = re.compile(r'(?<![:\\])//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`', re.S)
SH_TOKEN = re.compile(r'(?<![^\s])#[^\n]*|"(?:[^"\\]|\\.)*"|\'[^\']*\'')
HTML_KEEP = re.compile(r"<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->|<[^>]*>", re.S)
ATTRIBUTE = re.compile(r'(\b(?:alt|title|placeholder|aria-label|content)=)("[^"]*")')


def literal(string):
    return american(string) if read_by_people(string) else string


def code(text, token):
    return token.sub(lambda m: literal(m[0]) if m[0][0] in "\"'`" else m[0], text)


def python(text):
    lines, spans = text.splitlines(True), []
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    middle = getattr(tokenize, "FSTRING_MIDDLE", None)
    before = tokenize.NEWLINE
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        docstring = tok.type == tokenize.STRING and before in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
        if tok.type in (tokenize.STRING, middle) and not docstring:
            spans.append((starts[tok.start[0] - 1] + tok.start[1], starts[tok.end[0] - 1] + tok.end[1]))
        if tok.type not in (tokenize.NL, tokenize.COMMENT):
            before = tok.type
    for a, b in reversed(spans):
        text = text[:a] + literal(text[a:b]) + text[b:]
    return text


def html(text):
    def inside(match):
        tag = match[0]
        if tag.startswith("<script"):
            return code(tag, JS_TOKEN)
        return ATTRIBUTE.sub(lambda m: m[1] + american(m[2]), tag)

    out, at = [], 0
    for match in HTML_KEEP.finditer(text):
        out += [american(text[at:match.start()]), inside(match)]
        at = match.end()
    return "".join(out + [american(text[at:])])


def first_column(text):
    rows = []
    for line in text.split("\n"):
        key, tab, rest = line.partition("\t")
        rows.append(line if line.startswith("#") else american(key) + tab + rest)
    return "\n".join(rows)


def menu(text):
    """All of it but a setting's value, which is a word in a saved file."""
    rows = []
    for line in text.split("\n"):
        f = line.split("\t")
        saved = len(f) == 5 and f[1] == "word"
        rows.append("\t".join([*map(american, f[:3]), f[3], american(f[4])]) if saved else american(line))
    return "\n".join(rows)


def values(text):
    """JSON string values, never keys."""
    string = re.compile(r'("(?:[^"\\]|\\.)*")(\s*:)?')
    return string.sub(lambda m: m[0] if m[2] else literal(m[1]), text)


def rewritten(path, text):
    name, suffix = path.rsplit("/", 1)[-1], pathlib.PurePath(path).suffix
    if suffix == ".md":
        return apart(text, MD_KEEP, american)
    if path.startswith(("launcher/screen-text/", "launcher/menu-text/")):
        return first_column(text)
    if path == "launcher/menu.tsv":
        return menu(text)
    if name == "app.tsv":
        return american(text)
    if SKIP.search(path) or not path.startswith(PROGRAMS):
        return text
    if suffix in (".c", ".h", ".go"):
        return code(text, C_TOKEN)
    if suffix in (".js", ".mjs"):
        return code(text, JS_TOKEN)
    if suffix == ".py":
        return python(text)
    if suffix == ".sh":
        return code(text, SH_TOKEN)
    if suffix == ".html":
        return html(text)
    if suffix == ".json":
        return values(text)
    return text


def main():
    fix, found = "--fix" in sys.argv[1:], 0
    listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    for path in listed:
        file = ROOT / path
        if not path or SKIP.search(path) or file.is_symlink() or not file.is_file():
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if not (may_be_british(text) and ANY.search(text)) and not DATE.search(text):
            continue
        new = rewritten(path, text)
        if new == text:
            continue
        for number, (old, now) in enumerate(zip(text.split("\n"), new.split("\n")), 1):
            if old != now:
                found += 1
                print(f"{path}:{number}: {', '.join(sorted({m[0] for p in (ANY, DATE) for m in p.finditer(old)}))}")
        if fix:
            file.write_text(new, encoding="utf-8")
    return 0 if fix or not found else 1


if __name__ == "__main__":
    sys.exit(main())
