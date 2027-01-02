#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CL: independently check names and keyboard affordances of published static markup.

This is a prerequisite, not a browser accessibility-tree or viewport test.
"""
import argparse
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


@dataclass
class Element:
    tag: str
    attrs: dict
    parent: 'Element | None' = None
    content: list = field(default_factory=list)

    def text(self, root=True):
        if self.attrs.get("aria-hidden") == "true" or (not root and "hidden" in self.attrs):
            return ""
        if self.tag == "img":
            return self.attrs.get("alt", "")
        return " ".join(item.text(root=False) if isinstance(item, Element) else item
                        for item in self.content).strip()

    def ancestors(self):
        node = self.parent
        while node:
            yield node
            node = node.parent


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.nodes = []
        self.stack = []
        self.feed(html)
        self.ids = {n.attrs['id']: n for n in self.nodes if 'id' in n.attrs}
        self.labels = [n for n in self.nodes if n.tag == 'label']

    def handle_starttag(self, tag, attrs):
        parent = self.stack[-1] if self.stack else None
        node = Element(tag, dict(attrs), parent)
        self.nodes.append(node)
        if parent:
            parent.content.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack:
            self.stack[-1].content.append(data)

    def declared_name(self, node):
        # Deliberately a source name check, not an AccName implementation.
        # In particular placeholder and title alone do not count.
        refs = node.attrs.get('aria-labelledby', '').split()
        if refs:
            assert all(r in self.ids for r in refs), refs
            return ' '.join(self.ids[r].text() for r in refs).strip()
        if node.attrs.get('aria-label', '').strip():
            return node.attrs['aria-label'].strip()
        if node.tag in ('input', 'select', 'textarea'):
            key = node.attrs.get('id')
            if key:
                text = ' '.join(n.text() for n in self.labels if n.attrs.get('for') == key).strip()
                if text:
                    return text
            return next((n.text() for n in node.ancestors() if n.tag == 'label'), '')
        return node.text()


def check(doc):
    # Static wizard, setup, install and public help controls; dynamic links and
    # choices require a browser, not inference from HTML.
    named = 0
    pending = []
    for n in doc.nodes:
        if n.tag not in ('a', 'button', 'input', 'select', 'textarea', 'summary'):
            continue
        a = n.attrs
        if a.get('type') == 'hidden' or 'disabled' in a:
            continue
        assert a.get('tabindex') in (None, '0'), (n.tag, a)
        assert a.get('aria-hidden') != 'true', (n.tag, a)
        name = doc.declared_name(n)
        if n.tag == 'button' and not name and a.get('id') == 'look-more':
            pending.append('look-more receives its text when the wizard renders')
            continue
        assert name, (n.tag, a)
        named += 1
    # The wizard and installer have a programmatically focusable step heading.
    headings = []
    for n in doc.nodes:
        scoped = (n.tag == 'h1' and any(p.tag == 'main' and p.attrs.get('id')
                  in ('setup', 'make', 'install') for p in n.ancestors()))
        if scoped:
            assert n.attrs.get('tabindex') == '-1', n.attrs
            headings.append(n)
    assert headings
    # This control is explicitly keyboard-oriented rather than a mouse-only canvas.
    screen = doc.ids['screen']
    assert screen.attrs.get('tabindex') == '0' and doc.declared_name(screen)
    print(f'PASS: {named} statically named native controls, {len(headings)} focusable step headings, named keyboard preview')
    print(f'NOT TESTED in markup: {len(pending)} dynamically named button(s), dynamically rendered choices, true keyboard traversal, accessibility tree, phone layout')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    root = parser.parse_args().repo.resolve()
    with tempfile.TemporaryDirectory(prefix='bird-accessibility-') as tmp:
        out = Path(tmp) / 'site'
        subprocess.run([sys.executable, '-B', str(root / 'site/publish.py'), str(out)],
                       check=True, stdout=subprocess.DEVNULL)
        check(Document((out / 'index.html').read_text(encoding='utf-8')))
        for name in ('catalog.json', 'codes.json'):
            assert (out / name).read_bytes() == (root / 'site' / name).read_bytes(), name
        print('PASS: published catalog and setup-code inputs byte-identical')
    return 0


if __name__ == '__main__':
    sys.exit(main())
