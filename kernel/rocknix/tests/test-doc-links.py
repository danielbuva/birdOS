#!/usr/bin/env python3
"""Host-only audit of Markdown links, docs reachability and literal shell paths (no network)."""
import argparse
import html
import posixpath
import re
import subprocess
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[3]
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})(?:[ \t]+|$)(.*?)\s*$")
SETEXT = re.compile(r"^\s{0,3}(?:=+|-+)\s*$")
INLINE = re.compile(r"(?<!\\)!?\[(?:\\.|[^\[\]\\]|\[[^\[\]\n]*\])*\]\(")
REFERENCE = re.compile(r"^\s{0,3}\[[^\]\n]+\]:\s*(\S.*)$", re.M)
HTML_LINK = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*(["'])(.*?)\1""", re.I)
HTML_ANCHOR = re.compile(r"""<[a-z][^>]*?\b(?:id|name)\s*=\s*(["'])(.*?)\1""", re.I)
CODE = re.compile(r"(?<!`)(`+)(?!`).*?\1(?!`)", re.S)


def blank(text):
    return "".join("\n" if c == "\n" else " " for c in text)


def prose(text):
    """Mask fences/comments without shifting source line numbers."""
    lines = []
    fence = None
    for line in text.splitlines(keepends=True):
        match = FENCE.match(line)
        if fence:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not match[2].strip():
                fence = None
            lines.append(blank(line))
        elif match:
            fence = match[1]
            lines.append(blank(line))
        else:
            lines.append(line)
    return re.sub(r"<!--.*?(?:-->|\Z)", lambda m: blank(m[0]), "".join(lines), flags=re.S)


def destination(text, start):
    """Read a destination at start, preserving balanced URL parentheses."""
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text):
        return ""
    if text[start] == "<":
        end = text.find(">", start + 1)
        return text[start + 1:end] if end != -1 else ""
    depth = 0
    pos = start
    while pos < len(text):
        c = text[pos]
        if c == "\\" and pos + 1 < len(text):
            pos += 2
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            if depth == 0:
                break
            depth -= 1
        elif c.isspace() and depth == 0:
            break
        pos += 1
    return re.sub(r"\\([()\[\] ])", r"\1", text[start:pos])


def links(text):
    text = CODE.sub(lambda m: blank(m[0]), prose(text))
    for m in INLINE.finditer(text):
        yield text.count("\n", 0, m.start()) + 1, destination(text, m.end())
    for m in REFERENCE.finditer(text):
        yield text.count("\n", 0, m.start()) + 1, destination(text, m.start(1))
    for m in HTML_LINK.finditer(text):
        yield text.count("\n", 0, m.start()) + 1, m[2]


def slug(text):
    # GitHub uses visible heading text; drop inline destinations and markup.
    text = re.sub(r"!?(?:\[([^\]]+)\])\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]*>", "", text)
    text = html.unescape(text).strip().lower()
    # Letters, numbers, combining marks, spaces, hyphens and underscores
    # survive; punctuation/symbols do not.
    return "".join("-" if c == " " else c for c in text
                   if c in " _-" or unicodedata.category(c)[0] in "LMN")


# Only repository-root script paths in explicitly shell-tagged fences are
# checked. Do not interpret shell variables, example logs or relative paths
# whose working directory depends on an earlier cd, or run any commands.
ROOT_SCRIPT = re.compile(
    r"(?<![\w./$-])(?:\./)?((?:tools|kernel)/[\w./-]+\.(?:sh|py)|"
    r"run-host-tests\.sh|generate-launcher-menu\.py)(?=$|[\s\x22\x27;])"
)


def shell_paths(text):
    fence = None
    shell = False
    for number, line in enumerate(text.splitlines(), 1):
        match = FENCE.match(line)
        if fence:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not match[2].strip():
                fence = None
                shell = False
            elif shell and not line.lstrip().startswith("#"):
                # A comment may describe old paths; it is not a command.
                command = re.split(r"\s+#", line, maxsplit=1)[0]
                for item in ROOT_SCRIPT.finditer(command):
                    yield number, item[1]
        elif match:
            fence = match[1]
            shell = match[2].strip().lower() in {"sh", "bash", "shell"}


def anchors(text):
    text = prose(text)
    used = set()
    explicit = {html.unescape(m[2]) for m in HTML_ANCHOR.finditer(CODE.sub(lambda m: blank(m[0]), text))}
    previous = ""
    for line in text.splitlines():
        match = HEADING.match(line)
        title = None
        if match:
            title = re.sub(r"\s+#+\s*$", "", match[2])
        elif SETEXT.match(line) and previous.strip() and not previous.startswith((" ", "\t", "#")):
            title = previous.strip()
        if title is not None:
            base = slug(title)
            if base:
                choice = base
                n = 1
                while choice in used:
                    choice = f"{base}-{n}"
                    n += 1
                used.add(choice)
            previous = ""
        else:
            previous = line
    return used | explicit


def local_target(source, raw):
    """Return the local path and fragment, or None for an external link."""
    raw = html.unescape(raw)
    if not raw or raw.startswith("//"):
        return None
    parsed = urlsplit(raw)
    if parsed.scheme or parsed.netloc:
        return None
    path = unquote(parsed.path)
    if path.startswith("/"):
        target = posixpath.normpath(path.lstrip("/"))
    elif path:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    else:
        target = source
    return target, unquote(parsed.fragment)


def resolve(root, source, raw, tracked, dirs, anchor_cache):
    try:
        local = local_target(source, raw)
    except ValueError:
        return "malformed URL"
    if local is None:
        return None
    target, anchor = local
    if target not in tracked and target not in dirs:
        return f"missing tracked path: {target}"
    if not anchor:
        return None
    if target in dirs:
        if anchor == "readme":
            return None
        target = posixpath.join(target, "README.md")
    if target not in tracked:
        return f"missing anchor target: {target}"
    if target.lower().endswith(".md"):
        if target not in anchor_cache:
            anchor_cache[target] = anchors((root / target).read_text(encoding="utf-8"))
        if anchor not in anchor_cache[target]:
            return f"unknown heading/explicit anchor: {target}#{anchor}"
    else:
        # GitHub line anchors on tracked text files.
        line_range = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", anchor)
        if not line_range:
            return f"unknown non-Markdown anchor: {target}#{anchor}"
        first = int(line_range[1])
        last = int(line_range[2] or first)
        if target not in anchor_cache:
            anchor_cache[target] = len((root / target).read_bytes().splitlines())
        if not 1 <= first <= last <= anchor_cache[target]:
            return f"invalid line anchor: {target}#{anchor}"
    return None


def audit(root):
    paths = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"]).decode().split("\0")
    tracked = {p for p in paths if p}
    dirs = {"."}
    for path in tracked:
        parent = posixpath.dirname(path)
        while parent and parent not in dirs:
            dirs.add(parent)
            parent = posixpath.dirname(parent)
    cache = {}
    broken = []
    files = sorted(p for p in tracked if p.lower().endswith(".md"))
    count = 0
    graph = {source: set() for source in files}
    for source in files:
        text = (root / source).read_text(encoding="utf-8")
        if source == "README.md" or source.startswith("docs/"):
            for line, script in shell_paths(text):
                if script not in tracked:
                    broken.append((source, line, script, "missing tracked shell-example script"))
        for line, raw in links(text):
            why = resolve(root, source, raw, tracked, dirs, cache)
            try:
                relative = raw and not raw.startswith("//") and not urlsplit(raw).scheme
            except ValueError:
                relative = True
            if relative:
                count += 1
            if why:
                broken.append((source, line, raw, why))
            else:
                local = local_target(source, raw)
                if local:
                    target, _ = local
                    if target in dirs:
                        target = posixpath.join(target, "README.md") if target != "." else "README.md"
                    if target in graph:
                        graph[source].add(target)
    # A cycle of documents can have incoming links yet remain undiscoverable.
    # Follow only valid local links from the primary README, including pages
    # outside docs/ that serve as documentation indexes.
    seen = set()
    pending = ["README.md"] if "README.md" in graph else []
    while pending:
        page = pending.pop()
        if page in seen:
            continue
        seen.add(page)
        pending.extend(graph[page] - seen)
    if "README.md" in graph:
        for page in sorted(set(files) - seen):
            if page.startswith("docs/"):
                broken.append((page, 1, page, "unreachable from README.md"))
    return len(files), count, broken


def self_check():
    import tempfile
    text = """# Foo
## Foo
## Foo-1
## Foo
A title!
--------
## `H700` & résumé
<a id="named-anchor"></a>
```md
# Not a heading
[x](bad.md)
```
[x](other.md#some-title)
[ref]: other.md#some-title "title"
[x](#foo-2)
`[example](not-real.md)`
<a href="#named-anchor">anchor</a>
"""
    assert anchors(text) == {"foo", "foo-1", "foo-1-1", "foo-2", "a-title", "h700--résumé", "named-anchor"}
    assert [raw for _, raw in links(text)] == ["other.md#some-title", "#foo-2", "other.md#some-title", "#named-anchor"]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        subprocess.run(["git", "init", "-q", folder], check=True)
        (root / "README.md").write_text(
            "# Test\n[works](other.md#some-title)\n"
            "[external](https://example.invalid/missing#no-lookup)\n"
            "[external protocol-relative](//example.invalid/missing)\n"
            "`[literal](bad.md)`\n"
            "```md\n[example](bad.md#bad)\n```\n"
        )
        (root / "other.md").write_text("## Some title\n")
        subprocess.run(["git", "-C", folder, "add", "README.md", "other.md"], check=True)
        assert audit(root) == (2, 1, [])
        (root / "README.md").write_text("# Test\n[wrong](other.md#wrong)\n")
        files, count, bad = audit(root)
        assert (files, count) == (2, 1) and len(bad) == 1 and bad[0][3].startswith("unknown heading")
        # Two ordinary pages that link to each other are not reachable until
        # a valid link connects their cycle to the documentation index.
        (root / "docs").mkdir()
        (root / "docs/first.md").write_text("# First\n[Next](second.md)\n")
        (root / "docs/second.md").write_text("# Second\n[First](first.md)\n")
        (root / "README.md").write_text("# Test\n[Other](other.md)\n")
        subprocess.run(["git", "-C", folder, "add", "docs"], check=True)
        assert [item[0] for item in audit(root)[2]] == ["docs/first.md", "docs/second.md"]
        (root / "other.md").write_text("# Other\n[Research](/docs/first.md)\n")
        assert audit(root) == (4, 4, [])
        (root / "tools").mkdir()
        (root / "tools/current.sh").write_text("# ordinary example\n")
        subprocess.run(["git", "-C", folder, "add", "tools/current.sh"], check=True)
        (root / "docs/second.md").write_text(
            "# Second\n[First](first.md)\n"
            "```sh\n./tools/current.sh\npython3 tools/retired.py\n"
            "# tools/historical.sh\n```\n"
            "```text\ntools/example-log.sh\n```\n")
        findings = audit(root)[2]
        assert len(findings) == 1 and findings[0][2:] == (
            "tools/retired.py", "missing tracked shell-example script")
        (root / "docs/second.md").write_text(
            "# Second\n[First](first.md)\n```sh\n./tools/current.sh\n```\n")
        assert not audit(root)[2]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    self_check()
    files, count, broken = audit(args.root)
    for src, line, raw, why in broken:
        print(f"{src}:{line}: {raw}: {why}")
    print(f"Markdown: {files} files, {count} relative destinations, {len(broken)} link/reachability findings")
    raise SystemExit(bool(broken))
