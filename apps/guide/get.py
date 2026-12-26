#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""get.py list SOURCE FILE: the titles of a source's guides, one a line.
get.py SOURCE TITLE FILE: one guide as a text file for bird-guide.

SOURCE is wikibooks or strategywiki. Their text is CC BY-SA, which the file says
at its top. Images are not fetched: most are not under that license.
Says "pages DONE ALL" on stdout while it works, "error WHY" when it fails."""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

# pause: between requests. StrategyWiki's bot rules ask for ten seconds, and it is
# asked first before any handheld goes there. Wikimedia asks for one at a time.
SOURCES = {
    "wikibooks": {"name": "Wikibooks", "api": "https://en.wikibooks.org/w/api.php", "pause": 0.2,
                  "page": "https://en.wikibooks.org/wiki/",
                  # every book on its strategy guide shelf
                  "shelf": "Category:Subject:Strategy guides/all books"},
    "strategywiki": {"name": "StrategyWiki", "api": "https://strategywiki.org/w/api.php", "pause": 10,
                     "page": "https://strategywiki.org/wiki/", "shelf": None},
}
AGENT = "birdOS-guide/1"
# Wikimedia asks a program to say where it can be reached, and lets the ones that
# don't ask for less. The project's page and nothing about the person or the handheld.
CONTACT = {"wikibooks": " (https://github.com/danielbuva/birdos)"}
MOST = 8 << 20
# Templates that stand for a button or a direction: the word is what a reader needs.
BUTTONS = {"nes", "snes", "gb", "gbc", "gba", "n64", "gcn", "genesis", "sms", "gg", "psx", "psp", "ds", "arcade",
           "saturn", "dc", "pce", "neogeo", "a2600", "button", "key", "wii"}
# Templates that are page furniture: nothing in them is the guide.
NAVIGATION = ("header nav", "footer nav", "toc", "stub", "continue nav", "see also", "infobox", "game",
              "cleanup", "image", "wikipedia", "navbox", "ratings")


class Failed(Exception):
    pass


def pause(source):
    return float(os.environ.get("BIRD_GUIDE_PAUSE", SOURCES[source]["pause"]))


def ask(params, source="strategywiki"):
    name = SOURCES[source]["name"]
    url = os.environ.get("BIRD_GUIDE_API", SOURCES[source]["api"]) + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion="2"))
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT + CONTACT.get(source, "")}), timeout=30) as answer:
                data = json.load(answer)
        except (OSError, ValueError) as error:
            if getattr(error, "code", None) == 429:     # asking again at once is what it objects to
                raise Failed(name + " is busy. Try again in a minute.")
            if attempt == 2:
                raise Failed(name + " didn't answer. Try again later.")
            time.sleep(pause(source))
            continue
        if "error" in data:
            raise Failed(name + " said no: " + str(data["error"].get("code", ""))[:40])
        return data


def templates(text):
    """Innermost first, until none are left."""
    def one(match):
        parts = match.group(1).split("|")
        name = parts[0].strip().lower()
        plain = [p.strip() for p in parts[1:] if "=" not in p and p.strip()]
        if name.split("/")[0] in BUTTONS:
            return " ".join(plain)
        if name.startswith(NAVIGATION) or name.startswith(("#", ":")):
            return ""
        return " ".join(plain)
    for _ in range(12):
        text, count = re.subn(r"\{\{([^{}]*)\}\}", one, text)
        if not count:
            break
    return text


def tables(text):
    """A row a line, its cells between bars."""
    out, depth, row = [], 0, []

    def flush():
        if row:
            out.append("  " + " | ".join(c for c in row if c))
            row.clear()

    for line in text.split("\n"):
        s = line.strip()
        if s.startswith("{|"):
            flush()
            depth += 1
        elif depth and s.startswith("|}"):
            flush()
            depth -= 1
        elif depth and s.startswith("|-"):
            flush()
        elif depth and s.startswith(("|", "!")):
            for cell in re.split(r"\|\||!!", s[1:].lstrip("+")):
                # "style=... | words": what is before the single bar is layout
                row.append(re.sub(r"^[^|\[{]*=[^|\[]*\|", "", cell).strip())
        elif depth and row:
            row[-1] = (row[-1] + " " + s).strip()
        else:
            out.append(line)
    flush()
    return "\n".join(out)


def plain(text):
    """Wikitext as words. Sections stay as "== Name ==", which the reader lists."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<(ref|gallery|imagemap|timeline|score)\b[^>]*?(/>|>.*?</\1>)", "", text, flags=re.S | re.I)
    text = templates(text)
    text = re.sub(r"\[\[\s*(File|Image|Category)\s*:(?:[^\[\]]|\[\[[^\]]*\]\])*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]\]", lambda m: m.group(1).lstrip("/").rstrip("/"), text)
    text = re.sub(r"\[(?:https?:)?//\S+\s+([^\]]*)\]", r"\1", text)
    text = re.sub(r"\[(?:https?:)?//[^\]\s]*\]", "", text)
    text = tables(text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</?[a-zA-Z][^<>]*>", "", text)
    text = re.sub(r"'{2,}", "", text)
    text = re.sub(r"__[A-Z]+__", "", text)
    text = re.sub(r"^(=+)\s*(.*?)\s*\1\s*$", r"\n== \2 ==", text, flags=re.M)
    text = re.sub(r"^([*#:]+) *", lambda m: "  " * (len(m.group(1)) - 1) +
                  ("" if m.group(1)[-1] == ":" else "- "), text, flags=re.M)
    text = re.sub(r"^; *", "", text, flags=re.M)
    text = html.unescape(text).replace("\xa0", " ")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def order(title, texts):
    """As the first page and the guide's sidebar link them, then by name."""
    found = []
    for source in ("Template:" + title, title):
        for target in re.findall(r"\[\[\s*([^\]|#]*)", texts.get(source, "")):
            target = target.strip().replace("_", " ")
            if target.startswith("/"):
                target = title + target.rstrip("/")
            if target.startswith(title + "/") and target in texts and target not in found:
                found.append(target)
    rest = sorted(n for n in texts if n.startswith(title + "/") and n not in found)
    return ([title] if title in texts else []) + found + rest


def pages(data):
    for page in data.get("query", {}).get("pages", []):
        for revision in page.get("revisions", [])[:1]:
            content = revision.get("slots", {}).get("main", {}).get("content")
            if content is not None:
                yield page["title"], content


def shelf(source):
    """The titles of the books on the source's shelf. The whole list comes, so
    the source doesn't learn which game somebody plays by looking."""
    wanted = {"action": "query", "list": "categorymembers", "cmtitle": SOURCES[source]["shelf"],
              "cmlimit": "500", "cmnamespace": "0"}
    found, more = set(), {}
    while True:
        data = ask(dict(wanted, **more), source)
        found.update(page["title"].split("/")[0] for page in data.get("query", {}).get("categorymembers", []))
        more = data.get("continue")
        if not more or len(found) > 5000:
            return sorted(found)
        time.sleep(pause(source))


def guide(title, said=print, source="strategywiki"):
    name, base = SOURCES[source]["name"], SOURCES[source]["page"]
    wanted = {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main"}
    texts = dict(pages(ask(dict(wanted, titles=f"{title}|Template:{title}", redirects="1"), source)))
    names = [n for n in texts if not n.startswith("Template:")]
    if not names:
        raise Failed(name + " has no page of that name any more.")
    if title not in texts:                  # it moved
        title = names[0]
    listed, more, size = 1, {}, sum(map(len, texts.values()))
    while True:
        said(f"pages {listed - 1} {max(listed, 2)}")
        time.sleep(pause(source))
        data = ask(dict(wanted, generator="allpages", gapprefix=title + "/", gapfilterredir="nonredirects",
                        gaplimit="50", **more), source)
        for page, content in pages(data):
            size += len(content)
            texts[page] = content
        listed = len(texts)
        more = data.get("continue")
        if not more or size > MOST:
            break
    parts = []
    for page in order(title, texts):
        body = plain(texts[page])
        if len(body) < 40 or body.lower().startswith("#redirect"):
            continue
        short = page[len(title) + 1:] if page != title else title
        parts.append(f"== {short} ==\n\n{body}")
    if not parts:
        raise Failed("That guide has no text yet.")
    address = base + urllib.parse.quote(title.replace(" ", "_"))
    head = (f"{title}\nFrom {name}, by its contributors (see each page's history):\n{address}\n"
            "Text under CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/\n"
            "Changed: made into plain text, pictures left out.\n")
    return head + "\n" + "\n\n".join(parts) + "\n"


def write(path, text):
    """A new name, synced, then the real one: the games drive is exFAT."""
    part = path + ".part"
    with open(part, "w", encoding="utf-8") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
    if os.path.exists(path):
        os.unlink(path)
    os.rename(part, path)


def main():
    try:
        if sys.argv[1] == "list":
            source, path = sys.argv[2:4]
            write(path, "".join(title + "\n" for title in shelf(source)))
        else:
            source, title, path = sys.argv[1:4]
            write(path, guide(title, lambda line: print(line, flush=True), source))
    except Failed as error:
        print("error " + str(error), flush=True)
        return 1
    except OSError:
        print("error Couldn't write to the card. Is it full?", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
