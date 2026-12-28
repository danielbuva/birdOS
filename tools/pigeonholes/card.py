#!/usr/bin/env python3
"""The film's card with the Scraper installed, so the menu reads the box art that
tools/look/library.py puts on it.
usage: card.py STORAGE  (run by tools/look/demo.py)."""
import pathlib
import sys

apps = pathlib.Path(sys.argv[1]) / "bird-data/Bird/apps"
apps.mkdir(parents=True)
(apps / "installed.tsv").write_text(
    "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
