#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""get.py TITLE FILE: one StrategyWiki guide as a text file for bird-guide.

Its text is CC BY-SA, which the file says at its top. Images are not fetched:
most are not under that license. The site asks bots for one request in ten
seconds at most, so a request brings up to 50 pages at once.
Says "pages DONE ALL" on stdout while it works, "error WHY" when it fails."""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = os.environ.get("BIRD_GUIDE_API", "https://strategywiki.org/w/api.php")
PAUSE = float(os.environ.get("BIRD_GUIDE_PAUSE", "10"))
AGENT = "birdOS-guide/1"
MOST = 8 << 20
# Templates that stand for a button or a direction: the word is what a reader needs.
BUTTONS = {"nes", "snes", "gb", "gbc", "gba", "n64", "gcn", "genesis", "sms", "gg", "psx", "psp", "ds", "arcade",
           "saturn", "dc", "pce", "neogeo", "a2600", "button", "key", "wii"}
# Templates that are page furniture: nothing in them is the guide.
NAVIGATION = ("header nav", "footer nav", "toc", "stub", "continue nav", "see also", "infobox", "game",
              "cleanup", "image", "wikipedia", "navbox", "ratings")


class Failed(Exception):
    pass


def ask(params):
    url = API + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion="2"))
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as answer:
                data = json.load(answer)
        except (OSError, ValueError):
            if attempt == 2:
                raise Failed("StrategyWiki didn't answer. Try again later.")
            time.sleep(PAUSE)
            continue
        if "error" in data:
            raise Failed("StrategyWiki said no: " + str(data["error"].get("code", ""))[:40])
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


def guide(title, said=print):
    wanted = {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main"}
    texts = dict(pages(ask(dict(wanted, titles=f"{title}|Template:{title}", redirects="1"))))
    names = [n for n in texts if not n.startswith("Template:")]
    if not names:
        raise Failed("StrategyWiki has no page of that name any more.")
    if title not in texts:                  # it moved
        title = names[0]
    listed, more, size = 1, {}, sum(map(len, texts.values()))
    while True:
        said(f"pages {listed - 1} {max(listed, 2)}")
        time.sleep(PAUSE)
        data = ask(dict(wanted, generator="allpages", gapprefix=title + "/", gapfilterredir="nonredirects",
                        gaplimit="50", **more))
        for name, content in pages(data):
            size += len(content)
            texts[name] = content
        listed = len(texts)
        more = data.get("continue")
        if not more or size > MOST:
            break
    parts = []
    for name in order(title, texts):
        body = plain(texts[name])
        if len(body) < 40 or body.lower().startswith("#redirect"):
            continue
        short = name[len(title) + 1:] if name != title else title
        parts.append(f"== {short} ==\n\n{body}")
    if not parts:
        raise Failed("That guide has no text yet.")
    address = "https://strategywiki.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
    head = (f"{title}\nFrom StrategyWiki, by its contributors (see each page's history):\n{address}\n"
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
    title, path = sys.argv[1:3]
    try:
        write(path, guide(title, lambda line: print(line, flush=True)))
    except Failed as error:
        print("error " + str(error), flush=True)
        return 1
    except OSError:
        print("error Couldn't write to the card. Is it full?", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
